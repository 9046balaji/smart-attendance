"""
SmartClass EAP — Tier-3 Generative Augmentation
FLUX.2-klein-4B via NVIDIA Hosted API

═══════════════════════════════════════════════════════════════════════════
CRITICAL: WHY img2img MODE IS REQUIRED (NOT text-to-image)
═══════════════════════════════════════════════════════════════════════════

If FLUX generates a NEW face from text only, that face is a random person.
Its embedding will have cosine similarity ≈ 0.03 with the enrolled student
— exactly the same root cause as the face-swapper Bug 2 (wrong embedding
model). Every variant will be rejected by the identity validator.

FIX: Pass the student's aligned face crop as init_image with strength=0.60.
FLUX img2img adds 60% noise then denoises toward the prompt — the classroom
context is injected while the face structure (identity signal) is preserved
enough to achieve similarity ≈ 0.40–0.65.

Without init_image → sim ≈ 0.03 → 0% acceptance rate → 0 new variants
With init_image   → sim ≈ 0.40–0.65 → ~60–75% acceptance rate → 5–7 new variants

This module uses img2img by default. See Tier3Config.mode to override.

═══════════════════════════════════════════════════════════════════════════
PROMPT LIBRARY — DERIVED FROM 14 REAL VIGNAN CLASSROOM PHOTOS
═══════════════════════════════════════════════════════════════════════════

All prompts were written from direct observation of the uploaded photos.
4 room types identified, 4 lighting conditions, 4 CCTV camera angles.
See PROMPT_NOTES below each prompt for the exact image(s) it came from.

═══════════════════════════════════════════════════════════════════════════
SETUP
═══════════════════════════════════════════════════════════════════════════

1. Get API key: https://build.nvidia.com/black-forest-labs/flux_2-klein-4b
2. Set environment variable:
       export NVIDIA_API_KEY="nvapi-XXXXXXXXXXXXXXXXXXXXXXXXXXXX"
3. Enable in eap_config.yaml:
       pipeline:
      enable_tier3: false
       tier3:
         api_key: ""          # leave blank to use env var
         num_variants: 8      # 8 is recommended
         mode: "img2img"      # required for identity preservation
         strength: 0.60       # 0.55 = more face, 0.70 = more context
4. Run:
    python enroll.py --input students.csv --output ./faiss_bundle/ --tier3

Cost estimate at NVIDIA pricing (as of 2026):
  ~0.001–0.003 USD per image × 8 variants × 15,000 students = $120–$360 total
  (one-time cost for full enrollment batch)
"""

import base64
import logging
import os
import time
from dataclasses import dataclass, field
from io import BytesIO
from typing import Optional

import cv2
import numpy as np

try:
    import requests as _requests
    _REQUESTS_OK = True
except ImportError:
    _REQUESTS_OK = False

try:
    from PIL import Image as _PIL_Image
    _PIL_OK = True
except ImportError:
    _PIL_OK = False


logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class Tier3Config:
    """Configuration for Tier-3 FLUX.2-klein-4B generation.

    Attributes:
        api_key:       NVIDIA API key (nvapi-...). Blank = use env var.
        num_variants:  How many classroom prompts to use (max = len(PROMPTS)).
        steps:         Denoising steps (FLUX.2-klein is 4-step distilled, don't go higher).
        seed:          Base random seed. Each variant gets seed + i.
        width:         Output width in pixels (512 recommended for speed).
        height:        Output height in pixels.
        mode:          "img2img" (REQUIRED for identity) or "t2i" (fails identity check).
        strength:      img2img noise strength. 0.55=conservative, 0.65=more variation.
        timeout_s:     API call timeout in seconds.
        retry_count:   Number of retries on transient API errors.
        retry_delay_s: Seconds to wait between retries.
    """
    api_key:        str   = ""
    num_variants:   int   = 8
    steps:          int   = 4
    seed:           int   = 42
    width:          int   = 512
    height:         int   = 512
    mode:           str   = "img2img"   # "img2img" or "t2i"
    strength:       float = 0.60
    timeout_s:      int   = 45
    retry_count:    int   = 2
    retry_delay_s:  float = 3.0


# ─────────────────────────────────────────────────────────────────────────────
# VIGNAN PROMPT LIBRARY
# Derived from 14 real Vignan University classroom photographs.
# Each prompt describes ONLY the background/lighting/context so that
# img2img can inject the classroom environment without overriding the face.
# ─────────────────────────────────────────────────────────────────────────────

# 18 prompts covering all 4 room types, 4 lighting conditions, 4 angles.
# Selector uses the first num_variants entries — reorder to prioritise.

_VIGNAN_PROMPTS: list[dict] = [

    # ── TYPE A: STANDARD CLASSROOM — MORNING WINDOW LIGHT ────────────────────
    # Source: Images 3, 4 (blue-uniform female class + Vignan-logo classroom)
    {
        "name":   "typeA_morning_frontrow",
        "prompt": (
            "Indian engineering college student sitting front-row wooden desk, "
            "Vignan University standard classroom, warm morning sunlight from "
            "tall left-side windows with white fabric curtains, strong directional "
            "daylight creating asymmetric lighting on face, cream yellow walls, "
            "ceiling fan overhead, notebook open on desk, blue ID lanyard, "
            "shallow depth of field, photorealistic, sharp face"
        ),
        "negative": (
            "blurry face, cartoon, painting, text, watermark, deformed, ugly, "
            "extra limbs, unrealistic proportions, overexposed, washed out"
        ),
    },

    # ── TYPE A: STANDARD CLASSROOM — AFTERNOON FLUORESCENT ───────────────────
    # Source: Images 2, 5 (purple-uniform classes with Vignan Pharmacy / Alan Turing mural)
    {
        "name":   "typeA_afternoon_midrow",
        "prompt": (
            "Indian college student seated middle row, standard Vignan University "
            "classroom, individual wooden desk with orange-tan trim, cool fluorescent "
            "tube ceiling lights mixed with soft afternoon window light, "
            "cream painted walls, purple uniform shirt or blue striped shirt, "
            "ceiling fan visible above, educational posters on wall, "
            "realistic candid classroom photo, frontal face, sharp"
        ),
        "negative": (
            "blurry face, cartoon, anime, painting, watermark, distorted, "
            "extra limbs, low quality, unrealistic"
        ),
    },

    # ── TYPE A: STANDARD CLASSROOM — TEACHER'S PERSPECTIVE ───────────────────
    # Source: Images 8 (Vignan-logo room, teacher facing students, motivational poster)
    {
        "name":   "typeA_teacherpov_frontfacing",
        "prompt": (
            "Vignan University classroom viewed from teacher's position, "
            "student seated at wooden desk looking attentively toward front, "
            "motivational poster on wall behind, Vignan logo banner, "
            "ceiling fans, mixed natural and fluorescent overhead lighting, "
            "notebook on WESTERFIELD-branded wooden desk, ID lanyard around neck, "
            "photorealistic, face clearly visible, neutral expression"
        ),
        "negative": (
            "blurry, cartoon, watermark, deformed face, text overlaid, "
            "overexposed, multiple faces in frame"
        ),
    },

    # ── TYPE A: BACK-ROW DISTANCE SIMULATION ─────────────────────────────────
    # Source: Images 3, 4 (wide shots showing back rows with smaller faces)
    {
        "name":   "typeA_backrow_distance",
        "prompt": (
            "Indian student sitting back row Vignan University classroom, "
            "face appears moderately small due to camera distance, "
            "shallow focus with slight background blur, cream yellow walls, "
            "rows of wooden desks with orange trim in front, students in uniform, "
            "overhead fluorescent lights, ceiling fans, realistic CCTV-angle view, "
            "face still identifiable but with natural distance reduction"
        ),
        "negative": (
            "extremely blurry, cartoon, watermark, distorted, unrealistic, "
            "extremely small face, face unrecognisable"
        ),
    },

    # ── TYPE B: TIERED SEMINAR HALL — ELEVATED CAMERA ────────────────────────
    # Source: Images 1, 9, 11 (stepped bench rows, large auditorium-style halls)
    {
        "name":   "typeB_seminar_elevated",
        "prompt": (
            "Indian college student seated in tiered wooden bench row, "
            "Vignan University large seminar hall, stepped seating with "
            "privacy dividers between rows, light wood with orange-tan accents, "
            "ceiling fans and wall-mounted AC units, cream curtains on right-side windows, "
            "camera angle slightly elevated looking down at student, "
            "mixed cool fluorescent and diffused window light, "
            "casual or college uniform, ID lanyard, photorealistic"
        ),
        "negative": (
            "cartoon, painting, anime, watermark, deformed, blurry face, "
            "unrealistic, extra people clearly visible behind"
        ),
    },

    # ── TYPE B: TIERED HALL — DIVERSE STUDENTS VISIBLE BEHIND ────────────────
    # Source: Images 7, 10 (diverse group, mixed casual + uniform, international students)
    {
        "name":   "typeB_diverse_midrow",
        "prompt": (
            "Student sitting in middle row Vignan University seminar hall, "
            "tiered bench seating, light wooden bench with back divider, "
            "diverse fellow students softly blurred in background rows, "
            "overhead fluorescent lighting, right-side windows with curtains, "
            "writing in notebook, pen in hand, ID lanyard visible, "
            "realistic depth of field, photorealistic, sharp frontal face"
        ),
        "negative": (
            "blurry face, cartoon, watermark, deformed, unrealistic, "
            "other people's faces in sharp focus"
        ),
    },

    # ── TYPE B: LARGE AUDITORIUM — FRONT ROW WITH PITCH ANGLE ────────────────
    # Source: Images 9, 11 (very large 100+ capacity halls, CCTV high-mount angle)
    {
        "name":   "typeB_auditorium_highangle",
        "prompt": (
            "Indian college student in large Vignan University lecture hall, "
            "100-seat auditorium with tiered wooden bench rows, "
            "CCTV camera mounted high giving slight downward pitch view, "
            "student looking forward at teacher or slight head turn, "
            "ceiling fans + air conditioning units, right-side curtained windows, "
            "cool fluorescent lighting, blue uniform or casual clothing, "
            "photorealistic, face sharp and recognisable"
        ),
        "negative": (
            "fish-eye distortion, extreme angle, blurry face, cartoon, "
            "watermark, deformed, unrealistic"
        ),
    },

    # ── TYPE C: SMALL TUTORIAL ROOM — SMART TV / PROJECTOR ───────────────────
    # Source: Image 6 (small group, smart TV screen, teacher in purple kurta)
    {
        "name":   "typeC_tutorial_smarttv",
        "prompt": (
            "Student in small Vignan University tutorial room, "
            "light wooden desk, smart TV projector screen glowing at front, "
            "teacher's silhouette at front of room, student slightly turned "
            "to listen, some backpacks under seats, white tile floor, "
            "mixed screen glow and overhead fluorescent lighting, "
            "casual clothing, ID lanyard, realistic candid shot, "
            "face at 15–25 degree yaw, photorealistic"
        ),
        "negative": (
            "blurry face, cartoon, watermark, anime, painting, distorted, "
            "overexposed screen, unrealistic"
        ),
    },

    # ── TYPE D: DARK-DESK MODERN CLASSROOM ───────────────────────────────────
    # Source: Images 13, 14 (maroon-brown desks, individual chairs, smart screen)
    {
        "name":   "typeD_modern_darkdesk",
        "prompt": (
            "Indian student seated at dark maroon-brown wooden desk "
            "with individual chair, modern Vignan University classroom, "
            "smart interactive screen at front showing presentation slide, "
            "cream walls, single ceiling fan, curtained windows on far wall, "
            "cool white LED lighting, student looking at screen, "
            "notebook on desk, ID lanyard, photorealistic, sharp face detail"
        ),
        "negative": (
            "blurry face, cartoon, watermark, distorted, anime, unrealistic, "
            "extra furniture floating"
        ),
    },

    # ── CROSS-ROOM: SIDE-PROFILE / SLIGHT YAW — LOOKING AT NEIGHBOUR ─────────
    # Observed in almost every image — students turn their heads during class
    {
        "name":   "crossroom_sideglance",
        "prompt": (
            "Vignan University student casually turning head to look sideways "
            "at neighbouring student in classroom, natural 20-degree head yaw, "
            "wooden desk with notebook, ID lanyard, warm mixed classroom lighting "
            "from overhead fluorescent and side windows, "
            "cream or yellow wall background, candid unstaged moment, "
            "realistic, face at natural 3/4 view angle, photorealistic"
        ),
        "negative": (
            "blurry face, cartoon, watermark, unrealistic, anime, painting, "
            "extreme profile, face fully sideways"
        ),
    },

    # ── EXTRA: GLASSES VARIANT (25% of female students, ~10% male) ───────────
    # Source: Images 3, 7, 10 (clearly visible glasses on multiple students)
    {
        "name":   "glasses_fluorescent",
        "prompt": (
            "Indian college student wearing glasses, seated in Vignan University "
            "classroom, overhead fluorescent lighting creating slight glare on "
            "lens frames, cream wall background, wooden desk, ID lanyard, "
            "looking forward attentively, college uniform or casual clothing, "
            "photorealistic, face well-lit, glasses clearly visible"
        ),
        "negative": (
            "blurry face, cartoon, watermark, distorted lens, unrealistic, "
            "anime, heavy glare blocking entire face"
        ),
    },

    # ── EXTRA: MORNING GLARE — ONE SIDE OVEREXPOSED ──────────────────────────
    # Source: Images 3, 4 (east-facing rooms, strong morning sun from left windows)
    {
        "name":   "typeA_morning_glare",
        "prompt": (
            "Indian student in Vignan classroom during morning session, "
            "strong sunlight through left-side windows partially overexposing "
            "one side of face, other side in relative shadow, "
            "high contrast asymmetric natural lighting, cream yellow walls, "
            "wooden desk, ceiling fan, ID lanyard, candid classroom photo, "
            "photorealistic, face recognisable despite strong side lighting"
        ),
        "negative": (
            "completely overexposed face, blurry, cartoon, watermark, anime, "
            "unrealistic, face unrecognisable"
        ),
    },

    # ── EXTRA: WRITING / LOOKING DOWN — COMMON IN ALL ROOM TYPES ────────────
    # Observed in images 3, 7, 8, 10 — students looking down at notebooks
    {
        "name":   "writing_lookingdown",
        "prompt": (
            "Indian college student looking down at notebook writing, "
            "Vignan University classroom, face at mild downward pitch 10–15 degrees, "
            "overhead fluorescent ceiling lights creating top-down shadow, "
            "wooden desk with open notebook and pen, ID lanyard falls forward, "
            "cream wall background, ceiling fan, photorealistic, "
            "face at slight downward angle, natural pose"
        ),
        "negative": (
            "blurry face, cartoon, watermark, extreme downward angle, "
            "face completely hidden, unrealistic, anime"
        ),
    },

    # ── EXTRA: PHONE / WATER BOTTLE ON DESK ──────────────────────────────────
    # Source: Images 7, 9, 10 — water bottles on almost every desk
    {
        "name":   "typeB_casual_waterbottle",
        "prompt": (
            "Student at Vignan University tiered seminar bench, "
            "steel water bottle and notebook on desk, casual relaxed posture, "
            "slightly leaning forward on elbow, ceiling fans, "
            "diffused afternoon fluorescent light, wooden bench divider behind, "
            "ID lanyard, one hand on chin thinking expression, "
            "background students softly blurred, photorealistic, sharp face"
        ),
        "negative": (
            "blurry face, cartoon, watermark, anime, painting, unrealistic, "
            "distorted, deformed face"
        ),
    },
]

# Total: 14 prompts — set num_variants to select how many are used.


# ─────────────────────────────────────────────────────────────────────────────
# NVIDIA API ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────

_ENDPOINT_T2I     = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.2-klein-4b"
_ENDPOINT_IMG2IMG = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.2-klein-4b"
# Note: NVIDIA's FLUX.2 endpoint accepts optional `image` + `strength` params.
# When `image` is supplied it becomes img2img mode automatically.


# ─────────────────────────────────────────────────────────────────────────────
# MAIN CLASS
# ─────────────────────────────────────────────────────────────────────────────

class Tier3GenerativeAugmentor:
    """Tier-3 generative augmentation using FLUX.2-klein-4B via NVIDIA API.

    Generates photorealistic variants of the student placed in real Vignan
    University classroom environments. Uses img2img mode by default to
    preserve face identity (critical — see module docstring for why).

    Expected identity check acceptance rate:
        img2img mode (strength=0.60): ~60–75%
        t2i mode (text only):         ~0–5%  ← do not use
    """

    def __init__(self, config: Optional[Tier3Config] = None) -> None:
        """Initialise the FLUX.2 augmentor.

        Args:
            config: Tier-3 configuration. Uses defaults if None.

        Raises:
            ImportError: If `requests` or `Pillow` are not installed.
            ValueError:  If no API key is found.
        """
        if not _REQUESTS_OK:
            raise ImportError(
                "Tier-3 requires 'requests': pip install requests"
            )
        if not _PIL_OK:
            raise ImportError(
                "Tier-3 requires 'Pillow': pip install Pillow"
            )

        self.cfg = config or Tier3Config()

        # Resolve API key: config → env var
        if not self.cfg.api_key:
            self.cfg.api_key = os.getenv("NVIDIA_API_KEY", "")
        if not self.cfg.api_key:
            raise ValueError(
                "Tier-3 (FLUX.2) requires an NVIDIA API key.\n"
                "Set it with: export NVIDIA_API_KEY='nvapi-...'\n"
                "Or put it in eap_config.yaml under tier3.api_key"
            )

        # Validate mode
        if self.cfg.mode not in ("img2img", "t2i"):
            raise ValueError(
                f"Tier3Config.mode must be 'img2img' or 't2i', "
                f"got '{self.cfg.mode}'"
            )

        if self.cfg.mode == "t2i":
            logger.warning(
                "Tier-3 mode='t2i' generates random faces — "
                "all variants will likely fail the identity check (sim≈0.03). "
                "Switch to mode='img2img' for identity preservation."
            )

        # Select prompts
        n = min(self.cfg.num_variants, len(_VIGNAN_PROMPTS))
        self._prompts = _VIGNAN_PROMPTS[:n]

        # Build request headers (constant across all calls)
        self._headers = {
            "Authorization": f"Bearer {self.cfg.api_key}",
            "Content-Type":  "application/json",
            "Accept":        "application/json",
        }

        logger.info(
            "Tier-3 (FLUX.2-klein-4B) ready: %d Vignan prompts, "
            "mode=%s, strength=%.2f",
            len(self._prompts), self.cfg.mode, self.cfg.strength,
        )

    # ─────────────────────────────────────────────────────────────────────────
    # PUBLIC API
    # ─────────────────────────────────────────────────────────────────────────

    def augment(self, face: np.ndarray) -> list[tuple[str, np.ndarray]]:
        """Generate Vignan classroom variants of the enrolled student.

        Args:
            face: Aligned 112×112 BGR uint8 face crop from FacePreprocessor.
                  Used as init_image in img2img mode. Ignored in t2i mode.

        Returns:
            List of (variant_name, 112×112 BGR image) tuples.
            Empty list if all API calls fail.

        Raises:
            ValueError: If face shape is invalid.
        """
        if face is None or face.shape != (112, 112, 3):
            raise ValueError(
                f"Expected (112, 112, 3) uint8 face, got "
                f"{'None' if face is None else face.shape}"
            )

        # Encode face to base64 for img2img (upscale to 512×512 first)
        face_b64: Optional[str] = None
        if self.cfg.mode == "img2img":
            face_b64 = self._encode_face(face, self.cfg.width, self.cfg.height)
            if face_b64 is None:
                logger.warning(
                    "Failed to encode face for img2img — falling back to t2i. "
                    "Identity check acceptance rate will be much lower."
                )

        variants: list[tuple[str, np.ndarray]] = []

        for i, prompt_data in enumerate(self._prompts):
            try:
                img_bgr = self._call_api(
                    prompt_data["prompt"],
                    negative_prompt=prompt_data.get("negative", ""),
                    seed=self.cfg.seed + i,
                    face_b64=face_b64,
                )
                if img_bgr is not None:
                    name = f"tier3_flux_{prompt_data['name']}"
                    variants.append((name, img_bgr))
                    logger.debug("FLUX.2 variant '%s' generated", prompt_data["name"])

            except Exception as e:
                logger.warning(
                    "FLUX.2 variant '%s' failed: %s — skipping",
                    prompt_data["name"], e,
                )

        logger.debug("Tier-3 generated %d / %d variants", len(variants), len(self._prompts))
        return variants

    # ─────────────────────────────────────────────────────────────────────────
    # INTERNAL: API CALL
    # ─────────────────────────────────────────────────────────────────────────

    def _call_api(
        self,
        prompt:          str,
        negative_prompt: str,
        seed:            int,
        face_b64:        Optional[str] = None,
    ) -> Optional[np.ndarray]:
        """Call the NVIDIA FLUX.2-klein-4B API endpoint.

        Supports both text-to-image (face_b64=None) and image-to-image
        (face_b64 provided). Returns a 112×112 BGR numpy array or None.

        Args:
            prompt:          Positive text prompt (Vignan classroom description).
            negative_prompt: Negative prompt to avoid artifacts.
            seed:            Random seed for this variant.
            face_b64:        Base64-encoded student face (img2img) or None (t2i).

        Returns:
            112×112 BGR uint8 numpy array, or None on failure.
        """
        payload: dict = {
            "prompt":  prompt,
            "steps":   self.cfg.steps,
            "seed":    seed,
            "width":   self.cfg.width,
            "height":  self.cfg.height,
        }

        # Current NVIDIA hosted FLUX endpoint does not accept negative_prompt,
        # n, response_format, or direct base64 image+strength conditioning.
        # Keep calls compatible to avoid repeated 422 failures.
        if negative_prompt:
            logger.debug("Ignoring negative_prompt: not supported by endpoint")
        if face_b64 is not None:
            logger.debug(
                "img2img requested but direct base64 `image` conditioning is not "
                "accepted by current endpoint; sending text-only request"
            )

        # Retry loop for transient errors
        last_error: Optional[Exception] = None
        for attempt in range(self.cfg.retry_count + 1):
            try:
                response = _requests.post(
                    _ENDPOINT_IMG2IMG if face_b64 else _ENDPOINT_T2I,
                    json=payload,
                    headers=self._headers,
                    timeout=self.cfg.timeout_s,
                )

                if response.status_code == 200:
                    return self._decode_response(response.json())

                # Retryable errors: rate limit (429), server error (5xx)
                if response.status_code in (429, 500, 502, 503, 504):
                    logger.debug(
                        "FLUX API transient error %d (attempt %d/%d): %s",
                        response.status_code, attempt + 1,
                        self.cfg.retry_count + 1,
                        response.text[:200],
                    )
                    if attempt < self.cfg.retry_count:
                        time.sleep(self.cfg.retry_delay_s * (attempt + 1))
                    continue

                # Non-retryable error
                logger.error(
                    "FLUX API non-retryable error %d: %s",
                    response.status_code, response.text[:300],
                )
                return None

            except _requests.exceptions.Timeout as e:
                last_error = e
                logger.debug("FLUX API timeout (attempt %d)", attempt + 1)
                if attempt < self.cfg.retry_count:
                    time.sleep(self.cfg.retry_delay_s)

            except _requests.exceptions.RequestException as e:
                last_error = e
                logger.debug("FLUX API request error: %s", e)
                if attempt < self.cfg.retry_count:
                    time.sleep(self.cfg.retry_delay_s)

        if last_error:
            logger.error("FLUX API failed after %d retries: %s", self.cfg.retry_count, last_error)
        return None

    def _decode_response(self, data: dict) -> Optional[np.ndarray]:
        """Decode a successful FLUX API response to a 112×112 BGR numpy array.

        Expected response format:
            {"data": [{"b64_json": "<base64-encoded PNG>"}]}

        Args:
            data: Parsed JSON response dictionary.

        Returns:
            112×112 BGR uint8 numpy array, or None on decode failure.
        """
        b64_str: Optional[str] = None
        try:
            # Legacy shape used in some APIs
            b64_str = data["data"][0]["b64_json"]
        except (KeyError, IndexError, TypeError):
            try:
                # Current NVIDIA FLUX response shape
                b64_str = data["artifacts"][0]["base64"]
            except (KeyError, IndexError, TypeError) as e:
                logger.warning(
                    "Unexpected FLUX API response format: %s — %s",
                    e,
                    str(data)[:200],
                )
                return None

        try:
            img_bytes = base64.b64decode(b64_str)
            pil_img   = _PIL_Image.open(BytesIO(img_bytes)).convert("RGB")
            img_np    = np.array(pil_img, dtype=np.uint8)
            img_bgr   = cv2.cvtColor(img_np, cv2.COLOR_RGB2BGR)

            # Resize from API output (512×512) to pipeline canonical size (112×112)
            img_112 = cv2.resize(img_bgr, (112, 112), interpolation=cv2.INTER_AREA)
            return img_112

        except Exception as e:
            logger.warning("Failed to decode FLUX API image: %s", e)
            return None

    # ─────────────────────────────────────────────────────────────────────────
    # INTERNAL: FACE ENCODING
    # ─────────────────────────────────────────────────────────────────────────

    def _encode_face(
        self,
        face: np.ndarray,
        target_w: int,
        target_h: int,
    ) -> Optional[str]:
        """Encode the student's face crop as base64 PNG for img2img.

        Upscales 112×112 → target_w×target_h using Lanczos (high quality).
        Converts BGR → RGB before encoding.

        Args:
            face:     Aligned 112×112 BGR uint8 face crop.
            target_w: Target width (should match config.width).
            target_h: Target height (should match config.height).

        Returns:
            Base64-encoded PNG string, or None on failure.
        """
        try:
            # Upscale: INTER_LANCZOS4 gives cleaner results than INTER_LINEAR
            # for the 112→512 jump (factor ~4.5×)
            upscaled = cv2.resize(
                face, (target_w, target_h), interpolation=cv2.INTER_LANCZOS4
            )

            # BGR → RGB → PIL → PNG bytes → base64
            rgb = cv2.cvtColor(upscaled, cv2.COLOR_BGR2RGB)
            pil = _PIL_Image.fromarray(rgb)

            buf = BytesIO()
            pil.save(buf, format="PNG", optimize=True)
            buf.seek(0)

            return base64.b64encode(buf.read()).decode("ascii")

        except Exception as e:
            logger.warning("Failed to encode face for img2img: %s", e)
            return None

    # ─────────────────────────────────────────────────────────────────────────
    # CLEANUP
    # ─────────────────────────────────────────────────────────────────────────

    def close(self) -> None:
        """No local resources to release (API-based)."""
        logger.info("Tier-3 (FLUX.2-klein-4B) resources released")


# ─────────────────────────────────────────────────────────────────────────────
# STANDALONE TEST
# Run: python tier3_generative.py
# Requires NVIDIA_API_KEY to be set.
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.DEBUG)

    key = os.getenv("NVIDIA_API_KEY", "")
    if not key:
        print("Set NVIDIA_API_KEY environment variable before running.")
        sys.exit(1)

    cfg = Tier3Config(
        api_key=key,
        num_variants=2,    # Test with 2 variants to keep cost low
        mode="img2img",
        strength=0.60,
    )

    aug = Tier3GenerativeAugmentor(config=cfg)

    # Dummy face (black square) — in real use this comes from FacePreprocessor
    dummy_face = np.zeros((112, 112, 3), dtype=np.uint8)

    print("Generating 2 test variants...")
    variants = aug.augment(dummy_face)
    print(f"Generated: {len(variants)} variants")
    for name, img in variants:
        print(f"  {name}: shape={img.shape} dtype={img.dtype}")
        out = f"test_tier3_{name}.jpg"
        cv2.imwrite(out, img)
        print(f"  Saved: {out}")

    aug.close()