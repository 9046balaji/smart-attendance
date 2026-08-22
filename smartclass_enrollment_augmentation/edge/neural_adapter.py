"""
SmartClass EAP — Contrastive Neural Adapter (P2-4)

Per-camera drift compensation via a lightweight trainable MLP adapter
appended to the frozen edge backbone (GhostFaceNetV2 / AdaFace).

ARCHITECTURE:
    [Face Input] → [Frozen GhostFaceNetV2] → 512-dim → [MLP Adapter] → 512-dim
                                                            ↑
                                              Async local gradient updates
                                              from pseudo-label confirmations
                                              (NFC card swipe + face match)

PURPOSE:
    Each classroom camera develops appearance priors for its specific student
    cohort. The adapter learns to map gradually-drifted face embeddings back
    into the enrolled student's FAISS neighbourhood without retraining the
    backbone. This provides camera-local drift correction — no round-trip
    to the hub for every drift event.

PSEUDO-LABEL GENERATION:
    When a student confirms identity via a secondary source (NFC card swipe,
    seat assignment, manual roll call), the edge camera generates a
    "pseudo-label" pairing:
        (face_embedding, confirmed_student_id)

    These pairs are queued for the adapter's local contrastive training worker.

TRAINING:
    - Loss: Triplet loss with online hard negative mining
    - Anchor: Confirmed face embedding
    - Positive: Enrolled template for confirmed student
    - Negative: Nearest enrolled template from a different student
    - Optimizer: AdamW with cosine annealing (lr=1e-4, T_max=50)
    - Update frequency: Every 50 pseudo-label accumulations (async worker)

USAGE:
    from edge.neural_adapter import NeuralAdapter, AdapterConfig

    adapter = NeuralAdapter(camera_id="room_101", config=AdapterConfig())
    adapted_emb = adapter.adapt(raw_embedding_512d)  # → adjusted 512-dim
    adapter.queue_pseudo_label(face_emb, student_id, enrolled_template)

DEPENDENCIES:
    torch (optional — graceful fallback to identity passthrough)
"""

from __future__ import annotations

import logging
import os
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────────────
# OPTIONAL TORCH IMPORT
# ──────────────────────────────────────────────────────────────────────────────

_TORCH_AVAILABLE = False
try:
    import torch
    from torch import nn, optim

    _TORCH_AVAILABLE = True
except ImportError:
    torch = None
    nn = None
    optim = None


# ──────────────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ──────────────────────────────────────────────────────────────────────────────


@dataclass
class AdapterConfig:
    """Configuration for the per-camera neural adapter.

    Attributes:
        embedding_dim: Input/output embedding dimensionality.
        hidden_dim: MLP hidden layer width.
        num_layers: Number of hidden layers in the adapter MLP.
        dropout: Dropout rate for regularization.
        learning_rate: AdamW optimizer learning rate.
        weight_decay: L2 regularization strength.
        batch_size: Mini-batch size for training updates.
        update_interval: Number of pseudo-labels to accumulate before training.
        triplet_margin: Margin for triplet loss.
        max_buffer_size: Maximum pseudo-label buffer size before oldest are evicted.
        checkpoint_dir: Directory for saving/loading adapter checkpoints.
        device: Torch device ("cpu" or "cuda").
    """

    embedding_dim: int = 512
    hidden_dim: int = 256
    num_layers: int = 2
    dropout: float = 0.1
    learning_rate: float = 1e-4
    weight_decay: float = 1e-5
    batch_size: int = 16
    update_interval: int = 50
    triplet_margin: float = 0.3
    max_buffer_size: int = 1000
    checkpoint_dir: str = "./edge_adapters/"
    device: str = "cpu"
    reg_weight: float = 0.25  # Manifold anchor regularization weight — keeps adapted embeddings
    # close to backbone distribution; prevents local overfitting


# ──────────────────────────────────────────────────────────────────────────────
# ADAPTER MLP (PyTorch)
# ──────────────────────────────────────────────────────────────────────────────

if _TORCH_AVAILABLE:

    class AdapterMLP(nn.Module):
        """Lightweight MLP adapter with channel-wise gating and manifold anchoring.

        Architecture:
            Linear(512, hidden) → LayerNorm → GELU → Dropout
            [x num_layers - 1]
            Linear(hidden, 512) → channel_gate residual → L2Norm

        The old scalar ``self.alpha`` applied the same residual weight to all
        512 embedding dimensions — it could not independently suppress
        per-dimension drift.  The new ``self.channel_gate`` (shape 512) learns
        a separate scale per dimension, letting the gate preserve stable
        dimensions and attenuate drifting ones independently.

        The training objective adds a manifold anchor loss:
            L_total = L_triplet + reg_weight * ||adapted - original||²
        This prevents the adapter from drifting far from the global backbone
        feature distribution when the local pseudo-label queue is small or
        not diverse enough (local overfitting, not "catastrophic forgetting").
        """

        def __init__(self, config: AdapterConfig) -> None:
            super().__init__()
            self.config = config

            layers = []
            in_dim = config.embedding_dim

            for i in range(config.num_layers):
                out_dim = config.hidden_dim if i < config.num_layers - 1 else config.embedding_dim
                layers.append(nn.Linear(in_dim, out_dim))
                if i < config.num_layers - 1:
                    layers.append(nn.LayerNorm(out_dim))
                    layers.append(nn.GELU())
                    layers.append(nn.Dropout(config.dropout))
                in_dim = out_dim

            self.mlp = nn.Sequential(*layers)

            # REFACTOR: Per-channel gate vector replaces scalar self.alpha.
            # Initialized near-zero (0.05) so the adapter starts as an identity
            # and gradually opens per-dimension gates during training.
            self.channel_gate = nn.Parameter(torch.ones(config.embedding_dim) * 0.05)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            """Forward pass with per-channel gated residual connection.

            Args:
                x: Input embeddings, shape (B, 512).

            Returns:
                Adjusted embeddings, shape (B, 512), L2-normalized.
            """
            residual = self.mlp(x)
            # Element-wise gate: each of the 512 dimensions has its own scale
            output = x + (self.channel_gate * residual)
            output = torch.nn.functional.normalize(output, p=2, dim=-1)
            return output

else:
    AdapterMLP = None  # type: ignore


# ──────────────────────────────────────────────────────────────────────────────
# PSEUDO-LABEL BUFFER
# ──────────────────────────────────────────────────────────────────────────────


@dataclass
class PseudoLabel:
    """A confirmed face-identity pairing for adapter training.

    Attributes:
        face_embedding: Raw embedding from the frozen backbone.
        student_id: Confirmed student identifier.
        enrolled_template: The student's enrolled anchor embedding.
        timestamp: When the confirmation was recorded.
    """

    face_embedding: np.ndarray
    student_id: str
    enrolled_template: np.ndarray
    timestamp: str = ""

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()


# ──────────────────────────────────────────────────────────────────────────────
# NEURAL ADAPTER
# ──────────────────────────────────────────────────────────────────────────────


class NeuralAdapter:
    """Per-camera contrastive neural adapter.

    Maintains a small trainable MLP that adjusts raw backbone embeddings
    to compensate for camera-specific drift (lighting, angle, resolution).
    Trains asynchronously from pseudo-labels generated by secondary
    identity confirmations (NFC swipe, manual check-in).

    If PyTorch is not available, falls back to identity passthrough
    (no-op adapter that returns embeddings unchanged).
    """

    def __init__(
        self,
        camera_id: str,
        config: AdapterConfig | None = None,
    ) -> None:
        """Initialize the neural adapter for a specific camera.

        Args:
            camera_id: Unique identifier for the edge camera.
            config: Adapter configuration. Uses defaults if None.
        """
        self._camera_id = camera_id
        self._config = config or AdapterConfig()
        self._pseudo_label_buffer: deque[PseudoLabel] = deque(
            maxlen=self._config.max_buffer_size,
        )
        self._training_count = 0
        self._total_updates = 0

        # Initialize PyTorch model if available
        self._model: AdapterMLP | None = None  # type: ignore
        self._optimizer = None
        self._triplet_loss = None

        if _TORCH_AVAILABLE and AdapterMLP is not None:
            self._device = torch.device(self._config.device)
            self._model = AdapterMLP(self._config).to(self._device)
            self._optimizer = optim.AdamW(
                self._model.parameters(),
                lr=self._config.learning_rate,
                weight_decay=self._config.weight_decay,
            )
            self._triplet_loss = nn.TripletMarginLoss(
                margin=self._config.triplet_margin,
            )

            # Try loading existing checkpoint
            self._load_checkpoint()

            logger.info(
                "NeuralAdapter initialized for camera '%s' (params=%d, device=%s)",
                camera_id,
                sum(p.numel() for p in self._model.parameters()),
                self._device,
            )
        else:
            logger.info(
                "NeuralAdapter for camera '%s' — PyTorch not available, using identity passthrough",
                camera_id,
            )

    @property
    def camera_id(self) -> str:
        """Get the camera identifier."""
        return self._camera_id

    @property
    def is_trained(self) -> bool:
        """Check if the adapter has been trained at least once."""
        return self._total_updates > 0

    def is_available(self) -> bool:
        """Check if the PyTorch adapter is available."""
        return self._model is not None

    # ─────────────────────────────────────────────────────────────────────────
    # INFERENCE
    # ─────────────────────────────────────────────────────────────────────────

    def adapt(self, embedding: np.ndarray) -> np.ndarray:
        """Apply the adapter to a raw backbone embedding.

        If the adapter model is not available (no PyTorch) or not yet
        trained, returns the input embedding unchanged (identity passthrough).

        Args:
            embedding: Raw 512-dim L2-normalized embedding from backbone.

        Returns:
            Adapted 512-dim L2-normalized embedding.
        """
        if self._model is None or not self.is_trained:
            return embedding

        self._model.eval()
        with torch.no_grad():
            x = torch.tensor(
                embedding.reshape(1, -1),
                dtype=torch.float32,
            ).to(self._device)
            y = self._model(x)
            result = y.cpu().numpy().flatten()

        return result

    def adapt_batch(self, embeddings: np.ndarray) -> np.ndarray:
        """Apply the adapter to a batch of embeddings.

        Args:
            embeddings: Array of shape (N, 512).

        Returns:
            Adapted embeddings of shape (N, 512).
        """
        if self._model is None or not self.is_trained:
            return embeddings

        self._model.eval()
        with torch.no_grad():
            x = torch.tensor(embeddings, dtype=torch.float32).to(self._device)
            y = self._model(x)
            return y.cpu().numpy()

    # ─────────────────────────────────────────────────────────────────────────
    # PSEUDO-LABEL QUEUE
    # ─────────────────────────────────────────────────────────────────────────

    def queue_pseudo_label(
        self,
        face_embedding: np.ndarray,
        student_id: str,
        enrolled_template: np.ndarray,
    ) -> dict:
        """Queue a confirmed face-identity pair for training.

        Args:
            face_embedding: Raw embedding from frozen backbone.
            student_id: Confirmed student ID (from NFC/manual).
            enrolled_template: Student's enrolled anchor embedding.

        Returns:
            Status dict with buffer size and training trigger info.
        """
        label = PseudoLabel(
            face_embedding=face_embedding.copy(),
            student_id=student_id,
            enrolled_template=enrolled_template.copy(),
        )
        self._pseudo_label_buffer.append(label)
        self._training_count += 1

        result = {
            "action": "queued",
            "buffer_size": len(self._pseudo_label_buffer),
            "training_count": self._training_count,
        }

        # Trigger training if enough labels have accumulated
        if self._training_count >= self._config.update_interval and self._model is not None:
            train_result = self._train_step()
            result.update(train_result)
            self._training_count = 0

        return result

    # ─────────────────────────────────────────────────────────────────────────
    # TRAINING
    # ─────────────────────────────────────────────────────────────────────────

    def _train_step(self) -> dict:
        """Run one training step using buffered pseudo-labels.

        Uses triplet loss with online hard negative mining:
          - Anchor: Raw face embedding (what the camera sees)
          - Positive: Enrolled template (what it should match)
          - Negative: Nearest template from a different student

        Returns:
            Training result dict with loss and timing info.
        """
        if not self._pseudo_label_buffer or self._model is None:
            return {"training": "skipped", "reason": "no_data_or_model"}

        self._model.train()
        t0 = time.perf_counter()

        # Prepare training batch from buffer
        labels = list(self._pseudo_label_buffer)
        batch_size = min(self._config.batch_size, len(labels))

        # Group by student for hard negative mining
        student_groups: dict[str, list[PseudoLabel]] = {}
        for label in labels:
            student_groups.setdefault(label.student_id, []).append(label)

        if len(student_groups) < 2:
            return {"training": "skipped", "reason": "need_2+_students"}

        # Build triplets
        anchors, positives, negatives = [], [], []
        student_ids = list(student_groups.keys())

        for _ in range(batch_size):
            # Random anchor student
            anchor_student = student_ids[np.random.randint(len(student_ids))]
            anchor_labels = student_groups[anchor_student]
            anchor_label = anchor_labels[np.random.randint(len(anchor_labels))]

            # Positive: enrolled template
            anchors.append(anchor_label.face_embedding)
            positives.append(anchor_label.enrolled_template)

            # Hard negative: the *most similar* enrolled template belonging to
            # a different student. A uniformly random negative is almost always
            # trivially separable, so the triplet loss saturates near zero and
            # the adapter learns nothing. Mining the nearest impostor is what
            # makes the margin informative.
            negatives.append(
                self._mine_hard_negative(
                    anchor_label.face_embedding,
                    anchor_student,
                    student_groups,
                )
            )

        # Convert to tensors
        anchor_t = torch.tensor(
            np.array(anchors),
            dtype=torch.float32,
        ).to(self._device)
        positive_t = torch.tensor(
            np.array(positives),
            dtype=torch.float32,
        ).to(self._device)
        negative_t = torch.tensor(
            np.array(negatives),
            dtype=torch.float32,
        ).to(self._device)

        # Forward pass through channel-gated adapter
        adapted_anchors = self._model(anchor_t)

        # Combined objective: triplet loss + manifold anchor regularization.
        # The anchor loss penalizes adapted embeddings that drift too far from
        # the original backbone output, preventing local overfitting on small
        # per-camera pseudo-label queues.
        loss_triplet = self._triplet_loss(adapted_anchors, positive_t, negative_t)
        loss_anchor = torch.mean(torch.sum((adapted_anchors - anchor_t) ** 2, dim=-1))
        loss = loss_triplet + (self._config.reg_weight * loss_anchor)

        # Backward + update
        self._optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(self._model.parameters(), 1.0)
        self._optimizer.step()

        self._total_updates += 1
        elapsed = (time.perf_counter() - t0) * 1000.0

        # Save checkpoint periodically
        if self._total_updates % 10 == 0:
            self._save_checkpoint()

        # Report mean channel gate magnitude as a proxy for "how active" the adapter is
        gate_magnitude = float(self._model.channel_gate.abs().mean().item())

        result = {
            "training": "completed",
            "loss": float(loss.item()),
            "loss_triplet": float(loss_triplet.item()),
            "loss_anchor": float(loss_anchor.item()),
            "total_updates": self._total_updates,
            "batch_size": batch_size,
            "elapsed_ms": elapsed,
            "channel_gate_mean": gate_magnitude,
        }

        logger.info(
            "Camera '%s' adapter update #%d: loss=%.4f "
            "(triplet=%.4f anchor=%.4f) gate_mean=%.4f (%.1fms)",
            self._camera_id,
            self._total_updates,
            loss.item(),
            loss_triplet.item(),
            loss_anchor.item(),
            gate_magnitude,
            elapsed,
        )

        return result

    @staticmethod
    def _mine_hard_negative(
        anchor_embedding: np.ndarray,
        anchor_student: str,
        student_groups: dict[str, list[PseudoLabel]],
    ) -> np.ndarray:
        """Return the enrolled template of the nearest impostor.

        Scans every template belonging to a student other than ``anchor_student``
        and returns the one with the highest cosine similarity to the anchor —
        the hardest negative currently available in the buffer.
        """
        best_template: np.ndarray | None = None
        best_sim = -np.inf

        for student_id, labels in student_groups.items():
            if student_id == anchor_student:
                continue
            for label in labels:
                sim = float(np.dot(anchor_embedding, label.enrolled_template))
                if sim > best_sim:
                    best_sim = sim
                    best_template = label.enrolled_template

        if best_template is None:
            # Caller guarantees >= 2 distinct students, so this is unreachable;
            # returning the anchor keeps the triplet well-formed if it ever is.
            return anchor_embedding
        return best_template

    # ─────────────────────────────────────────────────────────────────────────
    # CHECKPOINTING
    # ─────────────────────────────────────────────────────────────────────────

    def _checkpoint_path(self) -> str:
        """Get the checkpoint file path for this camera."""
        os.makedirs(self._config.checkpoint_dir, exist_ok=True)
        return os.path.join(
            self._config.checkpoint_dir,
            f"adapter_{self._camera_id}.pt",
        )

    def _save_checkpoint(self) -> None:
        """Save adapter weights + optimizer state."""
        if self._model is None:
            return

        path = self._checkpoint_path()
        try:
            torch.save(
                {
                    "model_state_dict": self._model.state_dict(),
                    "optimizer_state_dict": self._optimizer.state_dict(),
                    "total_updates": self._total_updates,
                    "camera_id": self._camera_id,
                    "config": {
                        "embedding_dim": self._config.embedding_dim,
                        "hidden_dim": self._config.hidden_dim,
                        "num_layers": self._config.num_layers,
                    },
                },
                path,
            )
            logger.debug("Adapter checkpoint saved: %s", path)
        except Exception as e:
            logger.error("Failed to save adapter checkpoint: %s", e)

    def _load_checkpoint(self) -> None:
        """Load adapter weights from checkpoint if available."""
        if self._model is None:
            return

        path = self._checkpoint_path()
        if not os.path.isfile(path):
            return

        try:
            # weights_only=True refuses to execute pickled code during load.
            # Adapter checkpoints live on the edge node's filesystem, so an
            # attacker who can drop a file there would otherwise get arbitrary
            # code execution the next time the camera process restarts.
            checkpoint = torch.load(
                path,
                map_location=self._device,
                weights_only=True,
            )

            # Verify architecture compatibility
            saved_config = checkpoint.get("config", {})
            if (
                saved_config.get("embedding_dim") != self._config.embedding_dim
                or saved_config.get("hidden_dim") != self._config.hidden_dim
                or saved_config.get("num_layers") != self._config.num_layers
            ):
                logger.warning("Adapter architecture mismatch — ignoring checkpoint")
                return

            self._model.load_state_dict(checkpoint["model_state_dict"])
            self._optimizer.load_state_dict(checkpoint["optimizer_state_dict"])
            self._total_updates = checkpoint.get("total_updates", 0)

            logger.info(
                "Loaded adapter checkpoint: %s (updates=%d)",
                path,
                self._total_updates,
            )
        except Exception as e:
            logger.warning("Failed to load adapter checkpoint: %s", e)

    def close(self) -> None:
        """Save checkpoint and release resources."""
        if self._model is not None:
            self._save_checkpoint()
            self._model = None
            self._optimizer = None
        logger.info("NeuralAdapter for camera '%s' closed", self._camera_id)
