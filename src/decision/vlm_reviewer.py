# /opt/smartclass/src/vlm_reviewer.py
"""
vlm_reviewer.py — VLM Face Verification Judge (Async)
SmartClass Attendance v2.0 — Edge Node

Uses InternVL2-2B (INT4-quantised, ~1.1 GB) as an async reasoning layer
to resolve borderline recognition candidates that fall in the uncertain
similarity band (e.g. 0.45-0.60).

The VLM is invoked as a binary same-person verifier:
  "Are these two face images the same person?"
   crop (live 112x112) vs. enrolled photo (first accepted variant)

Outcomes feed back into IdentityEvidenceEngine as evidence boosts/penalties.

Architecture
------------
  CameraPipeline (main thread)
    ↓  top1_sim in [review_low, review_high]
  ReviewQueue.add(...)          ← saves crop + JSONL entry (existing)
    ↓  VLMReviewer.submit(...)  ← enqueues (crop, enrolled_path, callback)
  Background thread
    → model.chat(crop, enrolled_crop)
    → callback(track_id, result: VLMResult)

Model
-----
  Model: OpenGVLab/InternVL2-2B (INT4 GPTQ or BNB 4-bit)
  Library: transformers >= 4.37
  VRAM: ~1.1 GB (INT4) — fits on RPi 5 with MPS or CPU-offload
  CPU latency: ~350 ms per pair (acceptable for async use)

When the model is unavailable the VLMReviewer falls back gracefully:
  all results are VLMResult(outcome="unavailable", confidence=0.0)
and do NOT inject evidence — the cosine-similarity decision stands.

Usage
-----
  reviewer = VLMReviewer(model_dir="models/internvl2")
  reviewer.start()

  # Register callback once per pipeline init:
  def on_result(track_id, result):
      if result.outcome == "same" and result.confidence >= 0.7:
          identity_engine.add_vlm_evidence(track_id, boost=0.15)

  reviewer.submit(track_id=42, crop=aligned_face,
                  enrolled_path="smartclass_enrollment_augmentation/output/...",
                  callback=on_result)

  reviewer.stop()
"""

import logging
import os
import queue
import threading
from collections.abc import Callable
from dataclasses import dataclass

import cv2
import numpy as np

logger = logging.getLogger(__name__)


# ── Result dataclass ────────────────────────────────────────────────────────


@dataclass
class VLMResult:
    """Outcome from the VLM face-verification pair call."""

    track_id: int
    outcome: str  # "same" | "different" | "uncertain" | "unavailable"
    confidence: float  # 0.0 - 1.0
    top_student_id: str  # the candidate we compared against
    reasoning: str  # short model explanation (for audit logs)


# ── Submission record ────────────────────────────────────────────────────────


@dataclass
class _VLMRequest:
    track_id: int
    crop: np.ndarray  # live 112x112 BGR
    enrolled_path: str  # path to enrolled variant image
    top_student_id: str
    callback: Callable[[int, VLMResult], None]


# ── VLM loader ───────────────────────────────────────────────────────────────


def _load_internvl2(model_dir: str):
    """
    Attempt to load InternVL2-2B from ``model_dir``.
    Returns (model, tokenizer) or (None, None) on failure.
    """
    if not os.path.isdir(model_dir):
        logger.warning(
            "VLMReviewer: model dir not found at %s. "
            "Download from HuggingFace: OpenGVLab/InternVL2-2B",
            model_dir,
        )
        return None, None

    try:
        from transformers import AutoModel, AutoTokenizer

        logger.info("VLMReviewer: loading InternVL2-2B from %s ...", model_dir)
        tokenizer = AutoTokenizer.from_pretrained(  # nosec B615
            model_dir,
            trust_remote_code=True,
            use_fast=False,
        )
        model = AutoModel.from_pretrained(  # nosec B615
            model_dir,
            trust_remote_code=True,
            torch_dtype="auto",
            low_cpu_mem_usage=True,
            load_in_4bit=True,  # BNB INT4, requires bitsandbytes
        )
        model.eval()
        logger.info("VLMReviewer: InternVL2-2B loaded (INT4).")
        return model, tokenizer

    except ImportError as exc:
        logger.warning(
            "VLMReviewer: required library missing (%s). "
            "Install: pip install transformers bitsandbytes accelerate",
            exc,
        )
        return None, None

    except Exception as exc:
        logger.error("VLMReviewer: failed to load InternVL2-2B: %s", exc)
        return None, None


# ── VLM inference helper ─────────────────────────────────────────────────────

_VLM_PROMPT = (
    "You are performing face identity verification for an attendance system. "
    "Look carefully at the two face images provided.\n"
    "Question: Are these two images of the same person?\n"
    "Answer with exactly one of:\n"
    "  SAME HIGH     — clearly the same person, confident match\n"
    "  SAME MEDIUM   — likely the same person, moderate confidence\n"
    "  DIFFERENT     — clearly different people\n"
    "  UNCERTAIN     — cannot determine with the available image quality\n"
    "Answer:"
)

_OUTCOME_MAP = {
    "SAME HIGH": ("same", 0.90),
    "SAME MEDIUM": ("same", 0.65),
    "DIFFERENT": ("different", 0.88),
    "UNCERTAIN": ("uncertain", 0.50),
}


def _run_vlm_inference(
    model, tokenizer, crop_bgr: np.ndarray, enrolled_path: str
) -> tuple[str, float, str]:
    """
    Run InternVL2-2B on (crop, enrolled) pair.
    Returns (outcome, confidence, reasoning_text).
    """
    try:
        import torch
        from PIL import Image

        # Prepare images
        crop_rgb = cv2.cvtColor(
            cv2.resize(crop_bgr.astype(np.uint8), (336, 336)),
            cv2.COLOR_BGR2RGB,
        )
        live_pil = Image.fromarray(crop_rgb)

        enr_img = cv2.imread(enrolled_path)
        if enr_img is None:
            return "unavailable", 0.0, "enrolled image not found"
        enr_bgr = cv2.resize(enr_img, (336, 336))
        enr_rgb = cv2.cvtColor(enr_bgr, cv2.COLOR_BGR2RGB)
        enrolled_pil = Image.fromarray(enr_rgb)

        # Build pixel_values tensor — InternVL2 expects a list of PIL images
        # concatenated along the sequence dimension
        from torchvision import transforms

        _tf = transforms.Compose(
            [
                transforms.ToTensor(),
                transforms.Normalize(
                    mean=(0.485, 0.456, 0.406), std=(0.229, 0.224, 0.225)
                ),
            ]
        )
        pv1 = _tf(live_pil).unsqueeze(0)
        pv2 = _tf(enrolled_pil).unsqueeze(0)
        pixel_values = torch.cat([pv1, pv2], dim=0)

        device = next(model.parameters()).device
        pixel_values = pixel_values.to(device)

        generation_config = {"max_new_tokens": 20, "do_sample": False}
        response = model.chat(
            tokenizer,
            pixel_values,
            _VLM_PROMPT,
            generation_config,
        )
        reasoning = response.strip()

        # Parse response
        for key, (outcome, conf) in _OUTCOME_MAP.items():
            if key in reasoning.upper():
                return outcome, conf, reasoning

        # Ambiguous reply
        return "uncertain", 0.5, reasoning

    except Exception as exc:
        logger.debug("VLM inference error: %s", exc)
        return "unavailable", 0.0, str(exc)


# ── Main class ────────────────────────────────────────────────────────────────


class VLMReviewer:
    """
    Async VLM face-identity verifier.

    submit() is non-blocking — the inference runs on a background thread.
    Results are delivered via the callback registered in each submit() call.

    Thread safety: a single worker thread drains the queue; the model is
    loaded once and never shared across threads.

    Parameters
    ----------
    model_dir:      path to InternVL2-2B weights (HuggingFace format)
    timeout_sec:    max seconds to wait for one model.chat() call;
                    exceeded calls return outcome="unavailable"
    max_queue_size: drop new requests when queue is full (avoid memory growth)
    """

    def __init__(
        self,
        model_dir: str = "models/internvl2",
        timeout_sec: float = 5.0,
        max_queue_size: int = 50,
    ):
        self._model_dir = model_dir
        self._timeout_sec = timeout_sec
        self._queue: queue.Queue[_VLMRequest | None] = queue.Queue(
            maxsize=max_queue_size
        )
        self._thread: threading.Thread | None = None
        self._running = False
        self._model = None
        self._tokenizer = None

    # ── Lifecycle ────────────────────────────────────────────────────────────

    def start(self) -> None:
        """Load model and start background worker thread."""
        self._model, self._tokenizer = _load_internvl2(self._model_dir)
        self._running = True
        self._thread = threading.Thread(
            target=self._worker,
            name="vlm-reviewer",
            daemon=True,
        )
        self._thread.start()
        status = "LOADED" if self._model is not None else "UNAVAILABLE (fallback mode)"
        logger.info("VLMReviewer started — model: %s", status)

    def stop(self, timeout: float = 10.0) -> None:
        """Signal worker to stop and wait for it."""
        self._running = False
        try:
            self._queue.put_nowait(None)  # sentinel
        except queue.Full:
            pass
        if self._thread is not None:
            self._thread.join(timeout=timeout)
        logger.info("VLMReviewer stopped.")

    # ── Public API ────────────────────────────────────────────────────────────

    def submit(
        self,
        track_id: int,
        crop: np.ndarray,
        enrolled_path: str,
        top_student_id: str,
        callback: Callable[[int, VLMResult], None],
    ) -> bool:
        """
        Non-blocking submission of a face-pair verification job.

        Returns True if enqueued, False if queue was full (request dropped).
        """
        req = _VLMRequest(
            track_id=track_id,
            crop=crop.copy(),
            enrolled_path=enrolled_path,
            top_student_id=top_student_id,
            callback=callback,
        )
        try:
            self._queue.put_nowait(req)
            return True
        except queue.Full:
            logger.debug("VLMReviewer: queue full, dropping track=%d", track_id)
            return False

    @property
    def queue_depth(self) -> int:
        return self._queue.qsize()

    # ── Worker ───────────────────────────────────────────────────────────────

    def _worker(self) -> None:
        logger.debug("VLMReviewer worker thread started.")
        while self._running:
            try:
                req = self._queue.get(timeout=1.0)
            except queue.Empty:
                continue

            if req is None:
                break  # sentinel

            result = self._process(req)
            try:
                req.callback(req.track_id, result)
            except Exception as exc:
                logger.error("VLM callback error for track=%d: %s", req.track_id, exc)

        logger.debug("VLMReviewer worker thread stopped.")

    def _process(self, req: _VLMRequest) -> VLMResult:
        if self._model is None or self._tokenizer is None:
            return VLMResult(
                track_id=req.track_id,
                outcome="unavailable",
                confidence=0.0,
                top_student_id=req.top_student_id,
                reasoning="model not loaded",
            )

        import concurrent.futures

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
            future = ex.submit(
                _run_vlm_inference,
                self._model,
                self._tokenizer,
                req.crop,
                req.enrolled_path,
            )
            try:
                outcome, conf, reasoning = future.result(timeout=self._timeout_sec)
            except concurrent.futures.TimeoutError:
                outcome, conf, reasoning = "unavailable", 0.0, "timeout"

        return VLMResult(
            track_id=req.track_id,
            outcome=outcome,
            confidence=conf,
            top_student_id=req.top_student_id,
            reasoning=reasoning,
        )
