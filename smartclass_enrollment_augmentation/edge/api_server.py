"""
SmartClass EAP — Edge Bundle Server

Serves compiled FAISS bundles to classroom edge nodes over HTTP.

A bundle is a directory produced by ``edge/edge_compiler.py`` containing:

    faiss_index.bin       FAISS index over 512-d L2-normalised vectors
    student_map.json      FAISS position -> student record (schema v2)
    bundle_manifest.json  SHA-256 checksums + index parameters

Edge nodes poll ``/api/v1/bundles`` to discover what is available, fetch the
manifest to decide whether their local copy is stale, then download the index
and student map. ``/api/v1/bundles/{id}/verify`` re-hashes the on-disk files
against the manifest so a node can confirm the server's copy is intact before
pulling ~100 MB over a classroom link.

Configuration (environment):
    BUNDLE_ROOT           Directory holding bundles (default /output/faiss_bundle)
    BUNDLE_CACHE_DIR      Scratch/cache directory (default /cache/bundles)
    RATE_LIMIT_ENABLED    "true" to enable the per-client request cap
    RATE_LIMIT_REQUESTS   Requests allowed per window (default 100)
    RATE_LIMIT_PERIOD     Window length in seconds (default 60)
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ──────────────────────────────────────────────────────────────────────────────

BUNDLE_ROOT = Path(os.environ.get("BUNDLE_ROOT", "/output/faiss_bundle")).resolve()
BUNDLE_CACHE_DIR = Path(os.environ.get("BUNDLE_CACHE_DIR", "/cache/bundles"))

RATE_LIMIT_ENABLED = os.environ.get("RATE_LIMIT_ENABLED", "false").lower() == "true"
RATE_LIMIT_REQUESTS = int(os.environ.get("RATE_LIMIT_REQUESTS", "100"))
RATE_LIMIT_PERIOD = int(os.environ.get("RATE_LIMIT_PERIOD", "60"))

INDEX_FILENAME = "faiss_index.bin"
MAP_FILENAME = "student_map.json"
MANIFEST_FILENAME = "bundle_manifest.json"

# A bundle id is a single directory name, or "default" for the bundle written
# directly into BUNDLE_ROOT. Anything with a separator or a dot-segment is
# rejected before it reaches the filesystem.
_BUNDLE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
DEFAULT_BUNDLE_ID = "default"

app = FastAPI(
    title="Edge Bundle Server",
    description="Serves compiled FAISS enrollment bundles to classroom edge nodes",
    version="1.0.0",
)


# ──────────────────────────────────────────────────────────────────────────────
# RATE LIMITING
# ──────────────────────────────────────────────────────────────────────────────

# NOTE: this bucket is per-process. The container runs uvicorn with multiple
# workers, so the effective cluster-wide limit is RATE_LIMIT_REQUESTS x workers.
# It is a courtesy throttle against a misbehaving edge node, not a security
# control; put a real limiter in the ingress proxy if you need a hard cap.
_request_log: dict[str, list[float]] = defaultdict(list)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    """Reject clients exceeding RATE_LIMIT_REQUESTS within RATE_LIMIT_PERIOD."""
    if not RATE_LIMIT_ENABLED or request.url.path == "/health":
        return await call_next(request)

    client = request.client.host if request.client else "unknown"
    now = time.monotonic()
    cutoff = now - RATE_LIMIT_PERIOD

    recent = [t for t in _request_log[client] if t > cutoff]
    if len(recent) >= RATE_LIMIT_REQUESTS:
        _request_log[client] = recent
        return JSONResponse(
            status_code=429,
            content={
                "detail": "Rate limit exceeded",
                "limit": RATE_LIMIT_REQUESTS,
                "period_seconds": RATE_LIMIT_PERIOD,
            },
            headers={"Retry-After": str(RATE_LIMIT_PERIOD)},
        )

    recent.append(now)
    _request_log[client] = recent
    return await call_next(request)


# ──────────────────────────────────────────────────────────────────────────────
# BUNDLE RESOLUTION
# ──────────────────────────────────────────────────────────────────────────────


def _is_bundle_dir(path: Path) -> bool:
    """A directory is a bundle if it holds an index and a student map."""
    return (path / INDEX_FILENAME).is_file() and (path / MAP_FILENAME).is_file()


def _resolve_bundle(bundle_id: str) -> Path:
    """Resolve a bundle id to a directory inside BUNDLE_ROOT.

    Raises:
        HTTPException: 400 for a malformed id or one that escapes BUNDLE_ROOT,
            404 when no such bundle exists.
    """
    if not _BUNDLE_ID_RE.match(bundle_id):
        raise HTTPException(status_code=400, detail="Invalid bundle id")

    candidate = BUNDLE_ROOT if bundle_id == DEFAULT_BUNDLE_ID else BUNDLE_ROOT / bundle_id

    # Defence in depth: even though the regex forbids separators and the id
    # cannot start with a dot, re-check the resolved path. A symlink planted
    # inside BUNDLE_ROOT could otherwise point anywhere on the filesystem.
    resolved = candidate.resolve()
    if resolved != BUNDLE_ROOT and BUNDLE_ROOT not in resolved.parents:
        logger.warning("Rejected bundle path outside root: %s", resolved)
        raise HTTPException(status_code=400, detail="Invalid bundle id")

    if not _is_bundle_dir(resolved):
        raise HTTPException(status_code=404, detail=f"Bundle not found: {bundle_id}")

    return resolved


def _list_bundles() -> list[dict[str, Any]]:
    """Enumerate every servable bundle under BUNDLE_ROOT."""
    found: list[dict[str, Any]] = []
    if not BUNDLE_ROOT.is_dir():
        return found

    candidates: list[tuple[str, Path]] = []
    if _is_bundle_dir(BUNDLE_ROOT):
        candidates.append((DEFAULT_BUNDLE_ID, BUNDLE_ROOT))
    for child in sorted(BUNDLE_ROOT.iterdir()):
        if child.is_dir() and _is_bundle_dir(child) and _BUNDLE_ID_RE.match(child.name):
            candidates.append((child.name, child))

    for bundle_id, path in candidates:
        entry: dict[str, Any] = {"bundle_id": bundle_id}
        index_file = path / INDEX_FILENAME
        try:
            stat = index_file.stat()
            entry["index_bytes"] = stat.st_size
            entry["modified_at"] = int(stat.st_mtime)
        except OSError:
            continue

        manifest = _read_manifest(path)
        if manifest:
            for key in (
                "target_path",
                "compiled_at",
                "total_students",
                "total_vectors",
                "schema_version",
            ):
                if key in manifest:
                    entry[key] = manifest[key]
            if isinstance(manifest.get("index"), dict):
                entry["index"] = manifest["index"]
        found.append(entry)

    return found


def _read_manifest(bundle_dir: Path) -> dict[str, Any] | None:
    """Load bundle_manifest.json, or None when absent or unreadable."""
    manifest_path = bundle_dir / MANIFEST_FILENAME
    if not manifest_path.is_file():
        return None
    try:
        with open(manifest_path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError) as e:
        logger.warning("Unreadable manifest at %s: %s", manifest_path, e)
        return None


def _sha256(path: Path) -> str:
    """SHA-256 hex digest of a file, read in chunks."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ──────────────────────────────────────────────────────────────────────────────
# ROUTES
# ──────────────────────────────────────────────────────────────────────────────


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness probe. Deliberately does no disk I/O.

    The container healthcheck calls this; making it depend on the bundle
    volume would restart a healthy server whenever storage is briefly slow.
    """
    return {"status": "healthy"}


@app.get("/api/v1/status")
def status() -> dict[str, Any]:
    """Readiness and inventory summary."""
    bundles = _list_bundles()
    return {
        "status": "healthy",
        "service": "edge-bundle-server",
        "bundle_root": str(BUNDLE_ROOT),
        "bundle_root_present": BUNDLE_ROOT.is_dir(),
        "bundle_count": len(bundles),
        "bundles": [b["bundle_id"] for b in bundles],
        "rate_limit_enabled": RATE_LIMIT_ENABLED,
    }


@app.get("/api/v1/bundles")
def list_bundles() -> dict[str, Any]:
    """List every bundle available for download."""
    bundles = _list_bundles()
    return {"count": len(bundles), "bundles": bundles}


@app.get("/api/v1/bundles/{bundle_id}/manifest")
def get_manifest(bundle_id: str) -> dict[str, Any]:
    """Return the bundle manifest: checksums, counts, index parameters.

    Edge nodes compare the manifest's checksums against their local copy to
    decide whether a re-download is needed.
    """
    bundle_dir = _resolve_bundle(bundle_id)
    manifest = _read_manifest(bundle_dir)
    if manifest is None:
        raise HTTPException(
            status_code=404,
            detail=f"Bundle '{bundle_id}' has no readable {MANIFEST_FILENAME}",
        )
    return manifest


@app.get("/api/v1/bundles/{bundle_id}/student_map")
def get_student_map(bundle_id: str) -> FileResponse:
    """Download student_map.json for a bundle."""
    bundle_dir = _resolve_bundle(bundle_id)
    return FileResponse(
        bundle_dir / MAP_FILENAME,
        media_type="application/json",
        filename=MAP_FILENAME,
    )


def _manifest_checksums(manifest: dict[str, Any]) -> dict[str, str]:
    """Map a manifest's recorded SHA-256 digests to bundle filenames.

    The aggregator writes digests under ``checksums`` keyed by field name
    (``faiss_index_bin_sha256`` / ``student_map_json_sha256``), not by
    filename. Translating here keeps the download and verify endpoints
    reading the format the compiler actually emits.
    """
    checksums = manifest.get("checksums") or {}
    if not isinstance(checksums, dict):
        return {}

    by_filename: dict[str, str] = {}
    for key, filename in (
        ("faiss_index_bin_sha256", INDEX_FILENAME),
        ("student_map_json_sha256", MAP_FILENAME),
    ):
        digest = checksums.get(key)
        if digest:
            by_filename[filename] = str(digest)
    return by_filename


@app.get("/api/v1/bundles/{bundle_id}/index")
def get_index(bundle_id: str) -> FileResponse:
    """Download faiss_index.bin for a bundle.

    The manifest's SHA-256 is echoed in an ``X-Bundle-Checksum`` header so a
    node can verify the transfer without a second request.
    """
    bundle_dir = _resolve_bundle(bundle_id)
    index_path = bundle_dir / INDEX_FILENAME

    headers: dict[str, str] = {}
    manifest = _read_manifest(bundle_dir)
    if manifest:
        expected = _manifest_checksums(manifest).get(INDEX_FILENAME)
        if expected:
            headers["X-Bundle-Checksum"] = str(expected)

    return FileResponse(
        index_path,
        media_type="application/octet-stream",
        filename=INDEX_FILENAME,
        headers=headers,
    )


@app.get("/api/v1/bundles/{bundle_id}/verify")
def verify_bundle(bundle_id: str) -> dict[str, Any]:
    """Re-hash the bundle's files and compare against its manifest.

    Lets a node confirm server-side integrity before starting a large
    download, and gives operators a cheap corruption check after a copy.
    """
    bundle_dir = _resolve_bundle(bundle_id)
    manifest = _read_manifest(bundle_dir)
    if manifest is None:
        raise HTTPException(
            status_code=404,
            detail=f"Bundle '{bundle_id}' has no readable {MANIFEST_FILENAME}",
        )

    recorded = _manifest_checksums(manifest)
    if not recorded:
        raise HTTPException(
            status_code=409,
            detail=f"Manifest for '{bundle_id}' records no file checksums",
        )

    files: dict[str, Any] = {}
    all_match = True
    for filename, expected in recorded.items():
        target = bundle_dir / filename
        if not target.is_file():
            files[filename] = {"status": "missing", "expected": expected}
            all_match = False
            continue
        try:
            actual = _sha256(target)
        except OSError as e:
            files[filename] = {"status": "unreadable", "error": str(e)}
            all_match = False
            continue

        matched = actual == expected
        all_match = all_match and matched
        files[filename] = {
            "status": "ok" if matched else "checksum_mismatch",
            "expected": expected,
            "actual": actual,
        }

    return {"bundle_id": bundle_id, "valid": all_match, "files": files}
