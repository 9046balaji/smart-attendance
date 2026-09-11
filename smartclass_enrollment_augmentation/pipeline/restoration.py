"""
SmartClass EAP — Face Restoration Module (CodeFormer)

Conditional face restoration for poor-quality enrollment photos.
Uses CodeFormer with fidelity weight w >= 0.7 to preserve identity
while sharpening blur artifacts.

CRITICAL: Do NOT use GFPGAN. It hallucinates facial features that
break identity embeddings. CodeFormer's discrete codebook approach
with fidelity weight prevents this.

Trigger condition: quality.status == "FLAG" (blur_score < 50)
Identity guardrail: if restored embedding drops > max_similarity_drop, rollback.

Dependencies (optional — restoration disabled when absent):
    pip install codeformer-pytorch basicsr facexlib
    # OR: pip install git+https://github.com/sczhou/CodeFormer.git
"""

import importlib.util
import logging
from dataclasses import dataclass

import cv2
import numpy as np

logger = logging.getLogger(__name__)


def _load_checkpoint(torch, model_path, device):
    """Load a restoration checkpoint, preferring the non-executing path.

    `torch.load(..., weights_only=False)` unpickles, which means loading a
    checkpoint runs whatever the file's author put in it. These weights are
    fetched over the network by download_models.py, so "the file is ours" is
    not an assumption worth making.

    `weights_only=True` restricts unpickling to tensors and plain containers.
    Every checkpoint this pipeline actually uses (CodeFormer, CodeFormer++) is
    exactly that, so the safe path is the normal path. The fallback exists so a
    non-conforming local checkpoint still loads rather than hard-failing an
    enrolment run — but it says so loudly, because at that point the file is
    executing code.
    """
    try:
        return torch.load(model_path, map_location=device, weights_only=True)
    except Exception as e:
        logger.warning(
            "Checkpoint %s could not be loaded in weights-only mode (%s); "
            "falling back to full unpickling, which EXECUTES code embedded in "
            "the file. Only proceed if you trust its origin.",
            model_path,
            e,
        )
        return torch.load(model_path, map_location=device, weights_only=False)  # nosec B614 - weights-only attempted first; see warning above

# Lazy import — restoration is optional

_CODEFORMER_AVAILABLE = importlib.util.find_spec("torch") is not None


@dataclass
class RestorationResult:
    """Result of a face restoration attempt.

    Attributes:
        restored_face: The restored 112x112 BGR face, or None if skipped.
        applied: Whether restoration was actually applied.
        model_name: Name of the restoration model used, if any.
        original_quality_score: Blur/quality score of the original face.
        restored_quality_score: Blur/quality score after restoration.
        similarity_to_original: Cosine similarity between original and
            restored embeddings (populated by caller after embedding).
        rollback_reason: If restoration was rolled back, the reason why.
    """

    restored_face: np.ndarray | None = None
    applied: bool = False
    model_name: str = ""
    original_quality_score: float = 0.0
    restored_quality_score: float = 0.0
    similarity_to_original: float = 1.0
    rollback_reason: str = ""


class FaceRestorer:
    """CodeFormer-based face restoration for low-quality enrollment photos.

    Uses fidelity weight w=0.7 to balance restoration vs. identity
    preservation.  Only activates when preprocessor flags the image
    (blur_score < 50).

    Usage:
        restorer = FaceRestorer(model_path="models/codeformer.pth")
        if restorer.is_available():
            result = restorer.restore(aligned_face)
    """

    def __init__(
        self,
        model_path: str = "",
        fidelity_weight: float = 0.7,
        device: str = "cpu",
    ) -> None:
        """Initialize the face restorer.

        Args:
            model_path: Path to CodeFormer .pth weights file.
                        Empty string disables restoration.
            fidelity_weight: w in [0, 1]. Higher = more identity fidelity.
                             Must be >= 0.7 per spec. Do not lower below 0.5.
            device: "cpu" or "cuda".
        """
        self._available = False
        self._model_path = model_path
        self._fidelity_weight = max(0.7, fidelity_weight)  # Enforce minimum
        if device == "cuda":
            try:
                import torch
                if not torch.cuda.is_available():
                    device = "cpu"
            except ImportError:
                device = "cpu"
        self._device = device
        self._net = None

        if not model_path:
            logger.info("FaceRestorer: no model path provided — disabled")
            return

        if not _CODEFORMER_AVAILABLE:
            logger.warning(
                "FaceRestorer: torch not installed — restoration disabled. "
                "Install: pip install codeformer-pytorch basicsr facexlib torch"
            )
            return

        try:
            self._load_codeformer(model_path, device)
            self._available = True
            logger.info(
                "FaceRestorer (CodeFormer) initialized: w=%.2f, device=%s",
                self._fidelity_weight,
                device,
            )
        except Exception as e:
            logger.warning("FaceRestorer initialization failed: %s — restoration disabled", e)

    def _load_codeformer(self, model_path: str, device: str) -> None:
        """Load CodeFormer network weights.

        Attempts to load the CodeFormer architecture from the
        codeformer-pytorch package. Falls back gracefully if the
        package structure differs across versions.
        """
        import torch

        # Try known import paths for CodeFormer architecture
        CodeFormerNet = None
        for import_path in [
            "codeformer.basicsr.archs.codeformer_arch",
            "codeformer.archs.codeformer_arch",
            "basicsr.archs.codeformer_arch",
        ]:
            try:
                mod = __import__(import_path, fromlist=["CodeFormer"])
                CodeFormerNet = mod.CodeFormer
                break
            except (ImportError, AttributeError):
                continue

        if CodeFormerNet is None:
            raise ImportError(
                "Cannot import CodeFormer architecture. "
                "Install: pip install codeformer-pytorch basicsr"
            )

        self._net = CodeFormerNet(
            dim_embd=512,
            codebook_size=1024,
            n_head=8,
            n_layers=9,
            connect_list=["32", "64", "128", "256"],
        ).to(device)

        checkpoint = _load_checkpoint(torch, model_path, device)
        if "params_ema" in checkpoint:
            self._net.load_state_dict(checkpoint["params_ema"])
        elif "params" in checkpoint:
            self._net.load_state_dict(checkpoint["params"])
        else:
            # Some checkpoints store state_dict at root level
            self._net.load_state_dict(checkpoint)
        self._net.eval()

    def is_available(self) -> bool:
        """Check if restoration is available and properly initialized."""
        return self._available

    def restore(self, aligned_face: np.ndarray) -> RestorationResult:
        """Restore a 112x112 aligned face using CodeFormer.

        The face is upscaled to 512x512 for CodeFormer processing,
        then downscaled back to 112x112 for pipeline compatibility.

        Args:
            aligned_face: 112x112 BGR uint8 ArcFace-aligned crop.

        Returns:
            RestorationResult with restored face if successful.
        """
        original_quality = self._compute_quality_score(aligned_face)

        if not self._available or self._net is None:
            return RestorationResult(
                restored_face=None,
                applied=False,
                original_quality_score=original_quality,
                rollback_reason="restoration_unavailable",
            )

        try:
            import torch

            # Upscale to 512x512 for CodeFormer (it expects 512x512 input)
            face_512 = cv2.resize(aligned_face, (512, 512), interpolation=cv2.INTER_LANCZOS4)

            # BGR -> RGB -> tensor [-1, 1]
            face_rgb = cv2.cvtColor(face_512, cv2.COLOR_BGR2RGB)
            face_t = torch.from_numpy(face_rgb).float().permute(2, 0, 1).unsqueeze(0)
            face_t = face_t / 127.5 - 1.0  # [0,255] -> [-1,1]
            face_t = face_t.to(self._device)

            with torch.no_grad():
                output = self._net(face_t, w=self._fidelity_weight, adain=True)[0]

            # Tensor -> BGR uint8
            restored_512 = output.squeeze(0).permute(1, 2, 0).cpu().numpy()
            restored_512 = np.clip((restored_512 + 1.0) * 127.5, 0, 255).astype(np.uint8)
            restored_512 = cv2.cvtColor(restored_512, cv2.COLOR_RGB2BGR)

            # Downscale back to 112x112
            restored = cv2.resize(restored_512, (112, 112), interpolation=cv2.INTER_LANCZOS4)
            restored_quality = self._compute_quality_score(restored)

            return RestorationResult(
                restored_face=restored,
                applied=True,
                model_name="codeformer",
                original_quality_score=original_quality,
                restored_quality_score=restored_quality,
            )

        except Exception as e:
            logger.warning("CodeFormer restoration failed: %s — keeping original", e)
            return RestorationResult(
                restored_face=None,
                applied=False,
                original_quality_score=original_quality,
                rollback_reason=f"restoration_error: {type(e).__name__}",
            )

    @staticmethod
    def _compute_quality_score(face: np.ndarray) -> float:
        """Compute a simple quality score (Laplacian variance) for a face.

        Higher values indicate sharper, higher-quality images.

        Args:
            face: BGR uint8 face image.

        Returns:
            Laplacian variance as a float.
        """
        if face is None or face.size == 0:
            return 0.0
        gray = cv2.cvtColor(face, cv2.COLOR_BGR2GRAY)
        return float(cv2.Laplacian(gray, cv2.CV_64F).var())


class RestoreFormerPlusPlusRestorer(FaceRestorer):
    """RestoreFormer++ face restoration for high-fidelity preservation.

    Uses RestoreFormer++ checkpoint directly on GPU.
    """

    def _load_codeformer(self, model_path: str, device: str) -> None:
        """Override to load RestoreFormer++ instead of CodeFormer."""
        import os
        import sys

        import torch

        # Add local repo to path to import architecture
        repo_path = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "models", "RestoreFormerPlusPlus")
        )
        if repo_path not in sys.path:
            sys.path.insert(0, repo_path)

        try:
            # VQVAEGANMultiHeadTransformer is the RestoreFormer++ arch
            from RestoreFormer.modules.vqvae.vqvae_arch import VQVAEGANMultiHeadTransformer

            # Initialize the model with parameters for RestoreFormer++
            self._net = VQVAEGANMultiHeadTransformer(
                embed_dim=256,
                n_embed=1024,
                double_z=False,
                z_channels=256,
                resolution=512,
                in_channels=3,
                out_ch=3,
                ch=64,
                ch_mult=[1, 2, 2, 4, 4, 8],
                num_res_blocks=2,
                attn_resolutions=[16],
                dropout=0.0,
                enable_mid=True,
                head_size=4,  # ++ uses 4 heads
                ex_multi_scale_num=1,
            ).to(device)

            checkpoint = _load_checkpoint(torch, model_path, device)
            if "state_dict" in checkpoint:
                state_dict = checkpoint["state_dict"]
            elif "params_ema" in checkpoint:
                state_dict = checkpoint["params_ema"]
            elif "params" in checkpoint:
                state_dict = checkpoint["params"]
            else:
                state_dict = checkpoint

            # Filter out discriminator parameters if any, or module prefixes
            clean_state_dict = {}
            for k, v in state_dict.items():
                if k.startswith("generator."):
                    clean_state_dict[k.replace("generator.", "")] = v
                elif not k.startswith("discriminator.") and not k.startswith("loss"):
                    clean_state_dict[k] = v

            # Might be some mismatched keys like 'generator.encoder.down.0...' vs 'encoder.down.0...'
            self._net.load_state_dict(clean_state_dict, strict=False)
            self._net.eval()

        except Exception as e:
            logger.error("Failed to load RestoreFormer++ architecture from %s: %s", repo_path, e)
            raise

    def restore(self, aligned_face: np.ndarray) -> RestorationResult:
        original_quality = self._compute_quality_score(aligned_face)

        if not self._available or self._net is None:
            return RestorationResult(
                restored_face=None,
                applied=False,
                original_quality_score=original_quality,
                rollback_reason="restoration_unavailable",
            )

        try:
            import torch

            # Upscale to 512x512
            face_512 = cv2.resize(aligned_face, (512, 512), interpolation=cv2.INTER_LANCZOS4)
            face_rgb = cv2.cvtColor(face_512, cv2.COLOR_BGR2RGB)
            face_t = torch.from_numpy(face_rgb).float().permute(2, 0, 1).unsqueeze(0)
            face_t = face_t / 127.5 - 1.0
            face_t = face_t.to(self._device)

            with torch.no_grad():
                output = self._net(face_t)
                if isinstance(output, tuple):
                    output = output[0]

            restored_512 = output.squeeze(0).permute(1, 2, 0).cpu().numpy()
            restored_512 = np.clip((restored_512 + 1.0) * 127.5, 0, 255).astype(np.uint8)
            restored_512 = cv2.cvtColor(restored_512, cv2.COLOR_RGB2BGR)

            restored = cv2.resize(restored_512, (112, 112), interpolation=cv2.INTER_LANCZOS4)
            restored_quality = self._compute_quality_score(restored)

            return RestorationResult(
                restored_face=restored,
                applied=True,
                model_name="restoreformer++",
                original_quality_score=original_quality,
                restored_quality_score=restored_quality,
            )

        except Exception as e:
            logger.warning("RestoreFormer++ restoration failed: %s — keeping original", e)
            return RestorationResult(
                restored_face=None,
                applied=False,
                original_quality_score=original_quality,
                rollback_reason=f"restoration_error: {type(e).__name__}",
            )
