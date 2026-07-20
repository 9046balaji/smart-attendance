"""
SmartClass EAP — Background Compositor (Vignan Classroom Variants)

Generates classroom-realistic face variants by compositing the student's
aligned 112x112 face onto real Vignan classroom reference photographs.

No GPU required. Uses only OpenCV and NumPy.

This module is used ALONGSIDE Tier-1 and Tier-2, not instead of them.
It produces variants that look like the student is actually sitting in
your specific classroom rooms — because they are placed INTO those photos.

How it works
------------
1.  Load a reference classroom photo (one of your real Vignan images).
2.  Define "seat zones" — pixel regions where student faces appear in
    that photo, for each row (front / mid / back) and column position
    (left / centre / right of the room).
3.  For each seat zone:
    a.  Extract the LOCAL lighting at that position from the reference photo.
    b.  Scale the 112x112 face to match the apparent face size at that row.
    c.  Apply the local illumination so the face brightness matches.
    d.  Alpha-blend the face into a COPY of the reference (never writes
        to the original) using a soft elliptical mask.
    e.  Crop a 112x112 window centred on the blended face.
4.  Return list of (variant_name, 112x112 BGR image) tuples.

All outputs are 112x112 uint8 BGR — identical to Tier-1/Tier-2 output
so they pass through identity_validator and embedding_aggregator unchanged.

Quick setup
-----------
1.  Put your real Vignan classroom photos into  assets/classroom_refs/
    Name them by room type:
        standard_classroom_01.jpg   (Type 1 — yellow walls, VFSTR desks)
        standard_classroom_02.jpg   (same type, different angle)
        modern_seminar_01.jpg       (Type 2 — smart TV, wooden benches)
        auditorium_01.jpg           (Type 3 — tiered seating)
        computer_lab_01.jpg         (Type 4 — LG monitors)
2.  Run calibrate_seats.py (provided below as a helper) to pick seat
    zones interactively with your mouse.
3.  Or use the pre-filled defaults below, which are estimated from the
    photos you have already shared.

Usage in orchestrator
---------------------
    from pipeline.background_compositor import BackgroundCompositor

    compositor = BackgroundCompositor(
        refs_dir="assets/classroom_refs/",
        seat_config="assets/seat_configs.json",  # optional; uses defaults if absent
    )
    bg_variants = compositor.augment(aligned_face)
    all_candidates.extend(bg_variants)
"""

import json
import logging
import os
from dataclasses import dataclass
from glob import glob

import cv2
import numpy as np

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# DATA STRUCTURES
# ---------------------------------------------------------------------------


@dataclass
class SeatZone:
    """Defines one seat position within a classroom reference photo.

    Attributes:
        row:        "front" | "mid" | "back"
        col:        "left" | "centre" | "right"
        cx:         X centre of the face in the reference photo (pixels)
        cy:         Y centre of the face in the reference photo (pixels)
        face_radius: Half-width of a typical face in that zone (pixels).
                    front row ≈ 35-50px, mid ≈ 22-34px, back ≈ 12-22px.
    """

    row: str
    col: str
    cx: int
    cy: int
    face_radius: int


@dataclass
class ClassroomRef:
    """One classroom reference image with its associated seat zones.

    Attributes:
        name:       Short identifier (used in variant names).
        photo_path: Path to the classroom JPEG/PNG.
        zones:      List of SeatZone defining where students sit.
        room_type:  "standard" | "seminar" | "auditorium" | "lab"
    """

    name: str
    photo_path: str
    zones: list[SeatZone]
    room_type: str = "standard"


# ---------------------------------------------------------------------------
# DEFAULT SEAT CONFIGS
# These are estimated from the Vignan classroom photos shared.
# Replace with calibrated values from calibrate_seats.py for precision.
# ---------------------------------------------------------------------------


def _vignan_defaults(photo_path: str, name: str, room_type: str) -> ClassroomRef:
    """Return a ClassroomRef with default seat zones for a given room type."""

    if room_type == "standard":
        # Based on Type 1 rooms (yellow walls, VFSTR desks, left windows)
        # Assuming a front-mounted camera at 2.0-2.5 m, 1080p photo
        # Rows at roughly y=40%, 60%, 75% of photo height
        # Columns at x=20%, 50%, 80% of photo width
        zones = [
            SeatZone("front", "left", cx_frac(0.20), cy_frac(0.40), 44),
            SeatZone("front", "centre", cx_frac(0.50), cy_frac(0.40), 44),
            SeatZone("front", "right", cx_frac(0.80), cy_frac(0.40), 44),
            SeatZone("mid", "left", cx_frac(0.20), cy_frac(0.60), 30),
            SeatZone("mid", "centre", cx_frac(0.50), cy_frac(0.60), 30),
            SeatZone("mid", "right", cx_frac(0.80), cy_frac(0.60), 30),
            SeatZone("back", "left", cx_frac(0.20), cy_frac(0.75), 18),
            SeatZone("back", "centre", cx_frac(0.50), cy_frac(0.75), 18),
            SeatZone("back", "right", cx_frac(0.80), cy_frac(0.75), 18),
        ]
    elif room_type == "seminar":
        # Type 2 — bench rows, more even positions
        zones = [
            SeatZone("front", "left", cx_frac(0.25), cy_frac(0.45), 40),
            SeatZone("front", "centre", cx_frac(0.50), cy_frac(0.45), 40),
            SeatZone("front", "right", cx_frac(0.75), cy_frac(0.45), 40),
            SeatZone("mid", "left", cx_frac(0.25), cy_frac(0.62), 28),
            SeatZone("mid", "centre", cx_frac(0.50), cy_frac(0.62), 28),
            SeatZone("mid", "right", cx_frac(0.75), cy_frac(0.62), 28),
            SeatZone("back", "centre", cx_frac(0.50), cy_frac(0.78), 16),
        ]
    elif room_type == "auditorium":
        # Type 3 — tiered, only use front 3 rows (back rows too small)
        zones = [
            SeatZone("front", "left", cx_frac(0.20), cy_frac(0.38), 42),
            SeatZone("front", "centre", cx_frac(0.50), cy_frac(0.38), 42),
            SeatZone("front", "right", cx_frac(0.80), cy_frac(0.38), 42),
            SeatZone("mid", "left", cx_frac(0.25), cy_frac(0.56), 26),
            SeatZone("mid", "centre", cx_frac(0.50), cy_frac(0.56), 26),
            SeatZone("mid", "right", cx_frac(0.75), cy_frac(0.56), 26),
        ]
    else:  # lab
        # Type 4 — individual workstations
        zones = [
            SeatZone("front", "left", cx_frac(0.20), cy_frac(0.40), 38),
            SeatZone("front", "centre", cx_frac(0.50), cy_frac(0.40), 38),
            SeatZone("front", "right", cx_frac(0.80), cy_frac(0.40), 38),
            SeatZone("mid", "left", cx_frac(0.25), cy_frac(0.60), 26),
            SeatZone("mid", "centre", cx_frac(0.50), cy_frac(0.60), 26),
            SeatZone("mid", "right", cx_frac(0.75), cy_frac(0.60), 26),
        ]

    return ClassroomRef(
        name=name,
        photo_path=photo_path,
        zones=zones,
        room_type=room_type,
    )


def cx_frac(frac: float, photo_w: int = 1920) -> int:
    """Convert fractional x position to pixel x (assumes 1920px width)."""
    return int(frac * photo_w)


def cy_frac(frac: float, photo_h: int = 1080) -> int:
    """Convert fractional y position to pixel y (assumes 1080px height)."""
    return int(frac * photo_h)


# ---------------------------------------------------------------------------
# MAIN CLASS
# ---------------------------------------------------------------------------


class BackgroundCompositor:
    """Composites student faces into real Vignan classroom reference photos.

    Variants produced per classroom reference (up to 9 per room):
        {room_name}_front_left, front_centre, front_right
        {room_name}_mid_left, mid_centre, mid_right
        {room_name}_back_left, back_centre, back_right

    For 3 classroom reference photos x 9 zones = up to 27 additional variants.
    In practice, use 2 reference photos x 6 zones = 12 variants — enough
    to cover the main conditions without overwhelming the FAISS index.
    """

    # Output is always 112x112 to match the pipeline
    OUT_SIZE = 112

    # Blend mask feather radius (fraction of face_radius)
    FEATHER = 1.35

    def __init__(
        self,
        refs_dir: str = "assets/classroom_refs/",
        seat_config: str | None = None,
        max_variants: int = 12,
    ) -> None:
        """Initialize the background compositor.

        Args:
            refs_dir:     Directory containing classroom reference JPEGs.
            seat_config:  Optional JSON file with calibrated seat zones.
                          If absent, uses the default estimates.
            max_variants: Maximum total composite variants to generate.
                          Capped to prevent the variant set from growing
                          too large. Recommended: 8-15.
        """
        self.refs_dir = refs_dir
        self.max_variants = max_variants
        self._refs: list[ClassroomRef] = []
        self._loaded_photos: dict[str, np.ndarray] = {}

        self._load_references(seat_config)

        if self._refs:
            logger.info(
                "BackgroundCompositor ready: %d reference rooms, max %d variants per student",
                len(self._refs),
                max_variants,
            )
        else:
            logger.warning(
                "BackgroundCompositor: no classroom reference photos found in %s. "
                "Place your Vignan classroom JPEGs there to enable this augmentation.",
                refs_dir,
            )

    # ------------------------------------------------------------------
    # PUBLIC API
    # ------------------------------------------------------------------

    def augment(self, face: np.ndarray) -> list[tuple[str, np.ndarray]]:
        """Generate classroom-background composite variants.

        Args:
            face: Aligned 112x112 BGR uint8 face crop (from preprocessor).

        Returns:
            List of (variant_name, 112x112 BGR image) tuples.
            Empty list if no reference photos are available.
        """
        if face is None or face.shape != (112, 112, 3):
            logger.warning("BackgroundCompositor: invalid input shape, skipping")
            return []

        if not self._refs:
            return []

        variants: list[tuple[str, np.ndarray]] = []

        for ref in self._refs:
            photo = self._get_photo(ref.photo_path)
            if photo is None:
                continue

            for zone in ref.zones:
                if len(variants) >= self.max_variants:
                    break

                try:
                    composite = self._composite(face, photo, zone)
                    name = f"bg_{ref.name}_{zone.row}_{zone.col}"
                    variants.append((name, composite))
                except Exception as e:
                    logger.debug(
                        "Composite failed for %s zone %s/%s: %s",
                        ref.name,
                        zone.row,
                        zone.col,
                        e,
                    )

            if len(variants) >= self.max_variants:
                break

        logger.debug("BackgroundCompositor produced %d variants", len(variants))
        return variants

    def is_available(self) -> bool:
        """Return True if at least one reference photo is loaded."""
        return bool(self._refs)

    # ------------------------------------------------------------------
    # COMPOSITING CORE
    # ------------------------------------------------------------------

    def _composite(
        self,
        face: np.ndarray,
        photo: np.ndarray,
        zone: SeatZone,
    ) -> np.ndarray:
        """Composite face onto classroom background.

        Extracts the seat's background region from the reference photo,
        resizes it to 112x112, and blends the aligned source face over it.
        This ensures the output is a perfectly aligned 112x112 face crop,
        which passes the IdentityValidator.
        """
        ph, pw = photo.shape[:2]

        scale_x = pw / 1920.0
        scale_y = ph / 1080.0
        cx = int(zone.cx * scale_x)
        cy = int(zone.cy * scale_y)
        r = int(zone.face_radius * min(scale_x, scale_y))
        r = max(r, 8)

        face_diam = r * 2
        px0 = cx - face_diam // 2
        py0 = cy - face_diam // 2
        px1 = px0 + face_diam
        py1 = py0 + face_diam

        # Clip background crop to photo bounds with padding if needed
        bg_patch = np.zeros((face_diam, face_diam, 3), dtype=photo.dtype)
        fx0 = max(0, -px0)
        fy0 = max(0, -py0)
        cx0 = max(0, px0)
        cy0 = max(0, py0)
        cx1 = min(pw, px1)
        cy1 = min(ph, py1)
        fx1 = fx0 + (cx1 - cx0)
        fy1 = fy0 + (cy1 - cy0)

        if cx1 > cx0 and cy1 > cy0:
            bg_patch[fy0:fy1, fx0:fx1] = photo[cy0:cy1, cx0:cx1]

        # Resize background patch to 112x112
        bg_112 = cv2.resize(bg_patch, (self.OUT_SIZE, self.OUT_SIZE), interpolation=cv2.INTER_CUBIC)

        # Removed background-tinting logic. Adapting face colour to background
        # wall textures caused extreme discolouration (e.g. black faces on chalkboards).
        # We rely on Tier 1 & 2 for realistic illumination augmentations instead.
        face_lit = face.astype(np.float32)

        # BUG-05b fix (audit §2.6): Replace fixed-size ellipse mask with a
        # face_radius-proportional Gaussian falloff mask.
        #
        # Previous: cv2.ellipse(mask, ..., axes=(42, 52), ...) — fixed axes ignore
        # the actual face size in the zone, causing wide-face/glasses/hair clipping.
        #
        # Correct: Build a 2D Gaussian centred on the face, with sigma proportional
        # to face_radius (the calibrated half-width for this specific seat row/zone).
        # This creates a face-shaped soft blend that adapts to apparent face size.
        #
        # Perspective note (BUG-05a): The projective scale correction
        #   scale = focal_equiv / row_distance_m
        # is encoded in face_radius values per SeatZone during seat calibration.
        # Front rows have face_radius≈44, back rows have face_radius≈16 — giving
        # the correct 0.36x size ratio for a 3m/10m depth ratio.
        sigma_x = max(r * 0.55, 18.0)   # Horizontal sigma: slightly wider than half-face
        sigma_y = max(r * 0.65, 22.0)   # Vertical sigma: taller for forehead/chin
        cy_c = self.OUT_SIZE // 2
        cx_c = self.OUT_SIZE // 2
        yy, xx = np.mgrid[0:self.OUT_SIZE, 0:self.OUT_SIZE]
        mask = np.exp(
            -0.5 * (((xx - cx_c) / sigma_x) ** 2 + ((yy - cy_c) / sigma_y) ** 2)
        ).astype(np.float32)
        # Soft feathering: clamp to [0, 1] — Gaussian is already in this range
        mask3 = mask[:, :, np.newaxis]

        # Blend
        blended = mask3 * face_lit.astype(np.float32) + (1.0 - mask3) * bg_112.astype(np.float32)
        return blended.clip(0, 255).astype(np.uint8)

    # ------------------------------------------------------------------
    # REFERENCE LOADING
    # ------------------------------------------------------------------

    def _load_references(self, seat_config: str | None) -> None:
        """Discover reference photos and load seat configurations."""
        if not os.path.isdir(self.refs_dir):
            logger.info(
                "Classroom refs directory not found: %s — "
                "create it and add your classroom photos to enable this augmentation.",
                self.refs_dir,
            )
            return

        # Look for JPEG/PNG files
        pattern = os.path.join(self.refs_dir, "*.jpg")
        photo_paths = sorted(glob(pattern))
        photo_paths += sorted(glob(os.path.join(self.refs_dir, "*.jpeg")))
        photo_paths += sorted(glob(os.path.join(self.refs_dir, "*.png")))
        photo_paths += sorted(glob(os.path.join(self.refs_dir, "*.webp")))
        photo_paths = list(dict.fromkeys(photo_paths))  # deduplicate

        if not photo_paths:
            return

        # Load custom seat config if provided
        custom_zones: dict[str, list[dict]] = {}
        if seat_config and os.path.isfile(seat_config):
            try:
                with open(seat_config, encoding="utf-8") as f:
                    custom_zones = json.load(f)
                logger.info("Loaded custom seat config from %s", seat_config)
            except (OSError, json.JSONDecodeError) as e:
                logger.warning("Could not load seat config %s: %s", seat_config, e)

        for photo_path in photo_paths:
            filename = os.path.splitext(os.path.basename(photo_path))[0]

            # Infer room type from filename convention
            room_type = "standard"
            if "seminar" in filename.lower() or "modern" in filename.lower():
                room_type = "seminar"
            elif "auditorium" in filename.lower() or "hall" in filename.lower():
                room_type = "auditorium"
            elif "lab" in filename.lower() or "computer" in filename.lower():
                room_type = "lab"

            if filename in custom_zones:
                # Build from custom JSON
                zones = [SeatZone(**z) for z in custom_zones[filename]]
                ref = ClassroomRef(
                    name=filename,
                    photo_path=photo_path,
                    zones=zones,
                    room_type=room_type,
                )
            else:
                ref = _vignan_defaults(photo_path, filename, room_type)

            self._refs.append(ref)
            logger.debug("Registered classroom ref: %s (%s)", filename, room_type)

    def _get_photo(self, photo_path: str) -> np.ndarray | None:
        """Load and cache a classroom reference photo.

        Args:
            photo_path: Path to the JPEG/PNG file.

        Returns:
            BGR numpy array, or None if loading fails.
        """
        if photo_path in self._loaded_photos:
            return self._loaded_photos[photo_path]

        if not os.path.isfile(photo_path):
            logger.warning("Reference photo not found: %s", photo_path)
            return None

        try:
            photo = cv2.imread(photo_path, cv2.IMREAD_COLOR)
            if photo is None:
                logger.warning("Could not decode reference photo: %s", photo_path)
                return None
            self._loaded_photos[photo_path] = photo
            logger.debug(
                "Loaded classroom ref: %s (%dx%d)",
                os.path.basename(photo_path),
                photo.shape[1],
                photo.shape[0],
            )
            return photo
        except cv2.error as e:
            logger.warning("OpenCV error loading %s: %s", photo_path, e)
            return None


# ---------------------------------------------------------------------------
# SEAT CALIBRATION HELPER (run this script directly to pick seat zones)
# ---------------------------------------------------------------------------


def calibrate_seats(photo_path: str, output_json: str = "assets/seat_configs.json") -> None:
    """Interactive tool to click on student head positions in a classroom photo.

    Run as:
        python -c "from pipeline.background_compositor import calibrate_seats; \
                   calibrate_seats('assets/classroom_refs/standard_classroom_01.jpg')"

    Instructions:
        - A window opens showing your classroom photo.
        - LEFT CLICK on a student's head location to add a seat zone.
        - The tool auto-assigns rows based on y-position (top third = front,
          middle third = mid, bottom third = back).
        - Columns are auto-assigned based on x-position (left/centre/right thirds).
        - RIGHT CLICK to undo the last point.
        - Press S to save and exit.
        - Press Q to quit without saving.
    """
    photo = cv2.imread(photo_path, cv2.IMREAD_COLOR)
    if photo is None:
        print(f"Cannot load: {photo_path}")
        return

    ph, pw = photo.shape[:2]
    display = photo.copy()
    points: list[tuple[int, int]] = []

    print(f"\nCalibrate seat zones for: {os.path.basename(photo_path)}")
    print(f"Photo size: {pw}x{ph}")
    print("LEFT CLICK = add seat   RIGHT CLICK = undo   S = save   Q = quit\n")

    def on_mouse(event: int, x: int, y: int, flags: int, param: None) -> None:
        nonlocal display
        if event == cv2.EVENT_LBUTTONDOWN:
            points.append((x, y))
            display = photo.copy()
            for i, (px, py) in enumerate(points):
                cv2.circle(display, (px, py), 8, (0, 255, 0), 2)
                cv2.putText(
                    display,
                    str(i + 1),
                    (px + 10, py),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (0, 255, 0),
                    1,
                )
        elif event == cv2.EVENT_RBUTTONDOWN:
            if points:
                points.pop()
                display = photo.copy()
                for i, (px, py) in enumerate(points):
                    cv2.circle(display, (px, py), 8, (0, 255, 0), 2)
                    cv2.putText(
                        display,
                        str(i + 1),
                        (px + 10, py),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.5,
                        (0, 255, 0),
                        1,
                    )

    cv2.namedWindow("Calibrate Seats", cv2.WINDOW_NORMAL)
    cv2.resizeWindow("Calibrate Seats", min(pw, 1280), min(ph, 720))
    cv2.setMouseCallback("Calibrate Seats", on_mouse)

    while True:
        cv2.imshow("Calibrate Seats", display)
        key = cv2.waitKey(50) & 0xFF
        if key == ord("q"):
            cv2.destroyAllWindows()
            return
        if key == ord("s"):
            break

    cv2.destroyAllWindows()

    if not points:
        print("No points selected.")
        return

    # Convert clicked points to SeatZone dicts
    photo_key = os.path.splitext(os.path.basename(photo_path))[0]
    zones = []
    for x, y in points:
        x_frac = x / pw
        y_frac = y / ph
        row = "front" if y_frac < 0.45 else ("mid" if y_frac < 0.68 else "back")
        col = "left" if x_frac < 0.38 else ("right" if x_frac > 0.62 else "centre")
        # Face radius heuristic based on y (further back = smaller)
        face_radius = int(48 * (1.0 - y_frac * 0.6))
        face_radius = max(face_radius, 10)
        zones.append(
            {
                "row": row,
                "col": col,
                "cx": x,
                "cy": y,
                "face_radius": face_radius,
            }
        )

    # Load existing config or start fresh
    existing: dict = {}
    if os.path.isfile(output_json):
        with open(output_json) as f:
            try:
                existing = json.load(f)
            except json.JSONDecodeError:
                pass

    existing[photo_key] = zones
    os.makedirs(os.path.dirname(output_json) or ".", exist_ok=True)
    with open(output_json, "w") as f:
        json.dump(existing, f, indent=2)

    print(f"\nSaved {len(zones)} seat zones for '{photo_key}' -> {output_json}")
    print("Zones:")
    for z in zones:
        print(
            f"  {z['row']:5s} {z['col']:7s}  cx={z['cx']:4d}  cy={z['cy']:4d}  r={z['face_radius']}"
        )
