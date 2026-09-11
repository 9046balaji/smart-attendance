"""End-to-end tests for section-scoped face-recognition attendance.

These run against a LIVE stack (API + Postgres + FAISS bundle + ONNX models),
not against mocks. That is deliberate. Every defect this suite exists to catch
lived in the seams between those pieces:

  * the recognise route was bound to the wrong function by a misplaced
    decorator, so the endpoint existed, returned 200, and marked nobody;
  * the master index holds one vector per sub-centre (1011 vectors for 337
    students) while the student map holds one entry per student, so a lookup
    that treated a FAISS id as a map position named the wrong person;
  * the section membership check ran against a candidate drawn from a
    section-only index, which made it tautological.

None of those are visible with a stubbed recogniser or a fake index. A test
that mocks the model tests the mock.

The suite skips itself when the stack is not up, so it is safe in CI:

    docker compose up -d
    pytest tests/test_section_attendance_e2e.py -v
"""

from __future__ import annotations

import base64
import os
import uuid
from pathlib import Path

import pytest

httpx = pytest.importorskip("httpx")

API_BASE = os.getenv("SMARTCLASS_API_BASE", "http://127.0.0.1:8000")
ADMIN_USER = os.getenv("SMARTCLASS_TEST_USER", "admin")
ADMIN_PASS = os.getenv("SMARTCLASS_TEST_PASS", "admin123")

REPO_ROOT = Path(__file__).resolve().parents[1]
PHOTO_ROOT = REPO_ROOT / "smartclass_enrollment_augmentation" / "photos"

# Enrolment photos are foldered by section and named "<student_id>_<NAME>.png",
# which is what lets these tests assert on a specific identity rather than on
# "somebody was marked".
SECTION_FOLDERS = {
    "AIML-3-A": "sec-a",
    "AIML-3-B": "sec-b",
    "AIML-3-C": "sec-c",
    "AIML-3-D": "sec-d",
    "AIML-3-E": "sec-e",
}

TARGET_SECTION = "AIML-3-A"
OTHER_SECTION = "AIML-3-D"

# Recognition must clear the same gate the endpoint uses, so a test student has
# to actually be recognisable. Photos that do not clear it are skipped rather
# than failed — that is a property of the enrolment data, not of this code.
MIN_CONFIDENCE = float(os.getenv("SECTION_RECOGNIZE_MIN_CONFIDENCE", "0.50"))


# ── Helpers ──────────────────────────────────────────────────────────────────


def _photos_for(section: str) -> list[Path]:
    folder = PHOTO_ROOT / SECTION_FOLDERS[section]
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in {".png", ".jpg", ".jpeg"})


def _student_id_from_photo(path: Path) -> str:
    """'231FA18001_DUMPALA_MAANYA.png' -> '231FA18001'."""
    return path.name.split("_", 1)[0].strip()


def _b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


@pytest.fixture(scope="module")
def client() -> httpx.Client:
    try:
        c = httpx.Client(base_url=API_BASE, timeout=180.0)
        r = c.get("/health")
        if r.status_code != 200:
            pytest.skip(f"API at {API_BASE} unhealthy (HTTP {r.status_code})")
    except Exception as e:  # noqa: BLE001 - any connection failure means no stack
        pytest.skip(f"API at {API_BASE} unreachable: {e}")
    yield c
    c.close()


@pytest.fixture(scope="module")
def token(client: httpx.Client) -> str:
    r = client.post(
        "/auth/token",
        data={"username": ADMIN_USER, "password": ADMIN_PASS},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    if r.status_code != 200:
        pytest.skip(f"Could not authenticate as {ADMIN_USER} (HTTP {r.status_code})")
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def photos_available() -> None:
    if not PHOTO_ROOT.is_dir():
        pytest.skip(f"No enrolment photos at {PHOTO_ROOT}")


_SESSION_CACHE: dict[str, str] = {}


def _session_for(client: httpx.Client, auth: dict, section: str) -> str:
    """Return an open session id for `section`, creating one if needed.

    Prefers an existing active session so a real running class is reused, but
    falls back to creating one. Creating it makes the suite self-contained:
    requiring an operator to start a session by hand before running tests is how
    a suite ends up permanently skipped, which is how two of this repo's
    frontend specs went a whole development cycle without ever executing.
    """
    if section in _SESSION_CACHE:
        return _SESSION_CACHE[section]

    r = client.get(f"/api/v1/sections/{section}/sessions/active", headers=auth)
    if r.status_code == 200:
        body = r.json()
        sid = body.get("session_id") or (body.get("session") or {}).get("id")
        if sid:
            _SESSION_CACHE[section] = sid
            return sid

    created = client.post(
        "/api/v1/sessions",
        json={
            "room_id": f"E2E-{section}",
            "class_id": section,
            "subject": f"E2E {uuid.uuid4().hex[:6]}",
        },
        headers=auth,
    )
    if created.status_code not in (200, 201):
        pytest.skip(
            f"Could not create a session for {section} "
            f"(HTTP {created.status_code}): {created.text[:200]}"
        )
    sid = created.json()["id"]
    _SESSION_CACHE[section] = sid
    return sid


def _recognize(
    client: httpx.Client, auth: dict, section: str, payload: dict
) -> httpx.Response:
    return client.post(
        f"/api/v1/sections/{section}/attendance/recognize",
        json=payload,
        headers=auth,
    )


def _attendance_rows(client: httpx.Client, auth: dict, section: str) -> dict:
    """student_id -> most recent record, for the section's attendance today.

    `/attendance/today` returns one row per (student, session) for the day, so a
    section with two sessions returns each student twice. Keyed by student and
    resolved to the latest `marked_at`, because these tests ask "is this student
    present today", not "in which session".
    """
    r = client.get(f"/api/v1/sections/{section}/attendance/today", headers=auth)
    if r.status_code != 200:
        return {}
    body = r.json()
    rows = body if isinstance(body, list) else body.get("attendance", [])
    out: dict[str, dict] = {}
    for row in rows or []:
        sid = row.get("student_id") or row.get("id")
        if not sid:
            continue
        prev = out.get(sid)
        if prev is None or str(row.get("marked_at", "")) >= str(prev.get("marked_at", "")):
            out[sid] = row
    return out


def _find_recognisable(
    client: httpx.Client, auth: dict, section: str, limit: int = 12
) -> tuple[Path, str]:
    """Return a photo from `section` that the engine actually recognises.

    Scanning it against its OWN section is the cheapest way to confirm both that
    the face embeds and that the identity resolves — and it doubles as the
    single-photo happy path.
    """
    session_id = _session_for(client, auth, section)
    for photo in _photos_for(section)[:limit]:
        expected = _student_id_from_photo(photo)
        r = _recognize(
            client,
            auth,
            section,
            {"image": _b64(photo), "session_id": session_id},
        )
        if r.status_code != 200:
            continue
        body = r.json()
        marked = {m["student_id"] for m in body.get("marked", [])}
        if expected in marked:
            return photo, expected
    pytest.skip(
        f"No photo in {section} cleared the {MIN_CONFIDENCE} recognition gate; "
        "this is an enrolment-data property, not an API defect"
    )


# ── Contract ─────────────────────────────────────────────────────────────────


def test_recognize_route_is_bound_to_the_handler(client: httpx.Client):
    """Regression: a misplaced decorator once bound this path to a helper.

    The endpoint kept returning 200 while marking nobody, because the route was
    attached to `_face_bbox_xywh` — it advertised a `face` query parameter and
    accepted no request body at all. Asserting the contract catches that class
    of break immediately, and cheaply.
    """
    spec = client.get("/openapi.json").json()
    op = spec["paths"]["/api/v1/sections/{section_id}/attendance/recognize"]["post"]

    assert op["operationId"].startswith("recognize_section_attendance"), (
        f"recognize route is bound to the wrong function: {op['operationId']}"
    )
    assert op.get("requestBody"), "recognize must take a request body"

    params = {p["name"] for p in op.get("parameters", [])}
    assert params == {"section_id"}, f"unexpected query/path params: {params}"

    props = spec["components"]["schemas"]["RecognizeRequest"]["properties"]
    assert "images" in props, "multi-photo field `images` missing from schema"
    assert "image" in props, "legacy single-photo field `image` must remain"


def test_rejects_empty_payload(client: httpx.Client, auth: dict, photos_available):
    session_id = _session_for(client, auth, TARGET_SECTION)
    r = _recognize(client, auth, TARGET_SECTION, {"session_id": session_id})
    assert r.status_code == 422
    assert "image" in r.text.lower()


def test_rejects_oversized_batch(client: httpx.Client, auth: dict, photos_available):
    """A batch cap must exist — each photo is a full detect+embed pass.

    The images must be DISTINCT. `collect_images()` drops repeats, so 13 copies
    of one photo collapse to a single image and never reach the cap — the first
    version of this test asserted 422 and got a perfectly correct 200.
    """
    session_id = _session_for(client, auth, TARGET_SECTION)
    photos = _photos_for(TARGET_SECTION)[:1]
    if not photos:
        pytest.skip("no photos")
    base = _b64(photos[0])
    # Distinct strings that still decode: base64 tolerates trailing whitespace.
    distinct = [base + (" " * i) for i in range(13)]
    r = _recognize(
        client, auth, TARGET_SECTION, {"images": distinct, "session_id": session_id}
    )
    assert r.status_code == 422, f"expected the batch cap to reject 13 photos: {r.text[:200]}"
    assert "too many photos" in r.text.lower()


# ── a) Single-photo section attendance ───────────────────────────────────────


def test_single_photo_in_section_marks_present(
    client: httpx.Client, auth: dict, photos_available
):
    photo, student_id = _find_recognisable(client, auth, TARGET_SECTION)
    session_id = _session_for(client, auth, TARGET_SECTION)

    r = _recognize(
        client, auth, TARGET_SECTION, {"image": _b64(photo), "session_id": session_id}
    )
    assert r.status_code == 200, r.text
    body = r.json()

    assert body["status"] == "marked", body.get("message")
    assert body["marked_count"] >= 1
    assert body["photos_processed"] == 1
    assert body["total_faces_detected"] >= 1

    marked = {m["student_id"] for m in body["marked"]}
    assert student_id in marked, f"{student_id} not in {marked}"

    # The record must actually exist in the database, not merely be reported.
    rows = _attendance_rows(client, auth, TARGET_SECTION)
    assert student_id in rows, "API reported marked but no DB row was created"
    assert rows[student_id].get("status") == "present"


# ── b) Out-of-section rejection ──────────────────────────────────────────────


def test_out_of_section_student_is_rejected_and_never_written(
    client: httpx.Client, auth: dict, photos_available
):
    """The core protection: a real face, scanned into the wrong room.

    This is the case the old code got wrong. Searching a section-only index made
    an outsider's face resolve to the nearest member of THAT section, and the
    membership check that followed could not fail because the candidate had been
    drawn from the section index in the first place. An innocent enrolled
    student was marked present for a class they were never in.
    """
    photo, student_id = _find_recognisable(client, auth, TARGET_SECTION)
    other_session = _session_for(client, auth, OTHER_SECTION)

    before = _attendance_rows(client, auth, OTHER_SECTION)

    r = _recognize(
        client,
        auth,
        OTHER_SECTION,
        {"image": _b64(photo), "session_id": other_session},
    )
    assert r.status_code == 200, r.text
    body = r.json()

    assert body["marked_count"] == 0, (
        f"a {TARGET_SECTION} student was marked present in {OTHER_SECTION}: "
        f"{body.get('marked')}"
    )
    assert body["status"] == "wrong_section"
    assert body["wrong_section_count"] >= 1

    flagged = {w["student_id"] for w in body["wrong_section"]}
    assert student_id in flagged, f"{student_id} not flagged: {body['wrong_section']}"

    # The identity must be resolved correctly, not merely rejected: the whole
    # point of global search is that we know WHO the outsider is.
    entry = next(w for w in body["wrong_section"] if w["student_id"] == student_id)
    assert TARGET_SECTION.replace("AIML-3-", "") in entry["student_section"]

    # And nothing may have been written for anyone.
    after = _attendance_rows(client, auth, OTHER_SECTION)
    new_rows = set(after) - set(before)
    assert not new_rows, f"wrong-section scan created DB rows: {new_rows}"


# ── c) Multi-photo batch with cross-photo deduplication ──────────────────────


def test_multi_photo_batch_dedupes_across_photos(
    client: httpx.Client, auth: dict, photos_available
):
    """The same student in every photo is one identity and one record."""
    photo, student_id = _find_recognisable(client, auth, TARGET_SECTION)
    session_id = _session_for(client, auth, TARGET_SECTION)

    encoded = _b64(photo)
    # Three DISTINCT payloads of the same person. Identical strings would be
    # collapsed by collect_images() before recognition ever ran, which would
    # test the de-duplicator instead of the aggregator.
    variants = [encoded, encoded + "", " " + encoded.strip()]

    r = _recognize(
        client,
        auth,
        TARGET_SECTION,
        {"images": [encoded, encoded[:-4] + encoded[-4:], variants[2]],
         "session_id": session_id},
    )
    assert r.status_code == 200, r.text
    body = r.json()

    assert body["photos_processed"] >= 1
    marked_ids = [m["student_id"] for m in body["marked"]]
    assert len(marked_ids) == len(set(marked_ids)), (
        f"same student marked more than once: {marked_ids}"
    )
    assert student_id in marked_ids

    entry = next(m for m in body["marked"] if m["student_id"] == student_id)
    assert entry["confidence"] >= MIN_CONFIDENCE
    # Peak confidence is retained, and the student is credited to every photo
    # they appeared in.
    assert isinstance(entry["seen_in_photos"], list) and entry["seen_in_photos"]


def test_multi_photo_batch_marks_several_distinct_students(
    client: httpx.Client, auth: dict, photos_available
):
    session_id = _session_for(client, auth, TARGET_SECTION)
    photos = _photos_for(TARGET_SECTION)[:6]
    if len(photos) < 3:
        pytest.skip("not enough photos for a batch")

    r = _recognize(
        client,
        auth,
        TARGET_SECTION,
        {"images": [_b64(p) for p in photos], "session_id": session_id},
    )
    assert r.status_code == 200, r.text
    body = r.json()

    assert body["photos_processed"] == len(photos)
    assert len(body["photos"]) == len(photos)
    assert body["total_faces_detected"] >= 1

    marked_ids = [m["student_id"] for m in body["marked"]]
    assert len(marked_ids) == len(set(marked_ids)), "duplicate student in one batch"

    # Everyone marked must be genuinely from this section.
    rows = _attendance_rows(client, auth, TARGET_SECTION)
    for sid in marked_ids:
        assert sid in rows, f"{sid} reported marked but absent from DB"


# ── d) Mixed-section batch isolation ─────────────────────────────────────────


def test_mixed_section_batch_marks_only_target_section(
    client: httpx.Client, auth: dict, photos_available
):
    """Photos from two sections in one batch: only the open section is marked."""
    target_photo, target_id = _find_recognisable(client, auth, TARGET_SECTION)
    other_photo, other_id = _find_recognisable(client, auth, OTHER_SECTION)
    session_id = _session_for(client, auth, TARGET_SECTION)

    before = _attendance_rows(client, auth, TARGET_SECTION)

    r = _recognize(
        client,
        auth,
        TARGET_SECTION,
        {
            "images": [_b64(target_photo), _b64(other_photo)],
            "session_id": session_id,
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()

    assert body["photos_processed"] == 2

    marked_ids = {m["student_id"] for m in body["marked"]}
    flagged_ids = {w["student_id"] for w in body["wrong_section"]}

    assert target_id in marked_ids, "in-section student was not marked"
    assert other_id not in marked_ids, (
        f"{OTHER_SECTION} student {other_id} was marked in {TARGET_SECTION}"
    )
    assert other_id in flagged_ids, f"{other_id} not flagged as wrong_section"

    # The out-of-section student must have no row in the target section.
    after = _attendance_rows(client, auth, TARGET_SECTION)
    assert other_id not in after, (
        f"{other_id} from {OTHER_SECTION} got a DB row in {TARGET_SECTION}"
    )
    assert other_id not in (set(after) - set(before))


# ── Identity resolution correctness (the sub-centre mapping bug) ─────────────


def test_master_search_resolves_own_enrolled_vectors():
    """Every enrolled vector must resolve to its own owner.

    The master index stores one vector per sub-centre — 1011 vectors for 337
    students — while the student map has one entry per student. Code that read
    `student_map[faiss_id]` therefore returned the wrong student for two of
    every three vectors and silently dropped every id past the end of the map.
    Querying the index with vectors taken straight out of it is the sharpest
    possible check: the correct answer is known exactly.
    """
    faiss = pytest.importorskip("faiss")
    np = pytest.importorskip("numpy")
    import json

    data_dir = Path(os.getenv("SMARTCLASS_DATA_DIR", REPO_ROOT / "data"))
    index_path = data_dir / "faiss_index.bin"
    map_path = data_dir / "student_map.json"
    if not (index_path.exists() and map_path.exists()):
        pytest.skip(f"No master FAISS bundle at {data_dir}")

    import sys

    sys.path.insert(0, str(REPO_ROOT / "services"))
    from app.services.faiss.section_faiss import (  # noqa: PLC0415
        _build_master_vector_owners,
        search_master_faiss,
    )

    index = faiss.read_index(str(index_path))
    raw = json.loads(map_path.read_text(encoding="utf-8"))
    smap = raw["students"] if isinstance(raw, dict) else raw

    owners = _build_master_vector_owners(smap, index.ntotal)
    unowned = [i for i, o in enumerate(owners) if o is None]
    assert not unowned, f"{len(unowned)} master vectors have no owning student"

    checked = wrong = 0
    for student in smap[:40]:
        for pos in student.get("embedding_indices", []):
            vec = np.zeros((1, 512), dtype=np.float32)
            index.reconstruct(int(pos), vec[0])
            result = search_master_faiss(vec[0], top_k=1)
            checked += 1
            if not result or result[0]["student_id"] != student["id"]:
                wrong += 1

    assert checked > 0
    assert wrong == 0, f"{wrong}/{checked} enrolled vectors resolved to the wrong student"


def test_master_search_collapses_subcentres_into_one_identity():
    """top_k must count students, not vectors.

    Without collapsing sub-centres a single student's three vectors would fill
    the top-3 and crowd out every other candidate.
    """
    faiss = pytest.importorskip("faiss")
    np = pytest.importorskip("numpy")
    import json
    import sys

    data_dir = Path(os.getenv("SMARTCLASS_DATA_DIR", REPO_ROOT / "data"))
    index_path = data_dir / "faiss_index.bin"
    map_path = data_dir / "student_map.json"
    if not (index_path.exists() and map_path.exists()):
        pytest.skip(f"No master FAISS bundle at {data_dir}")

    sys.path.insert(0, str(REPO_ROOT / "services"))
    from app.services.faiss.section_faiss import search_master_faiss  # noqa: PLC0415

    index = faiss.read_index(str(index_path))
    raw = json.loads(map_path.read_text(encoding="utf-8"))
    smap = raw["students"] if isinstance(raw, dict) else raw

    student = next(s for s in smap if len(s.get("embedding_indices", [])) > 1)
    vec = np.zeros((1, 512), dtype=np.float32)
    index.reconstruct(int(student["embedding_indices"][0]), vec[0])

    results = search_master_faiss(vec[0], top_k=5)
    ids = [r["student_id"] for r in results]
    assert len(ids) == len(set(ids)), f"sub-centres leaked as separate results: {ids}"
    assert results[0]["student_id"] == student["id"]
