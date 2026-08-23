"""
sync_client.py — Edge Node Sync Client

Polls the central server for timetable schedule and FAISS index updates.
Runs in background threads, hot-swaps FAISS index in memory on update.

Ref: docs/07_TIMETABLE_SESSION_AUTOMATION.md
     docs/08_STUDENT_ENROLLMENT_PIPELINE.md
"""

import hashlib
import json
import logging
import os
import random
import threading
import time
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)

# X-1: Channel name must match what enrollment.py publishes on.
# enrollment.py publishes to "faiss_update" (the original channel name).
_FAISS_UPDATE_CHANNEL = "faiss_update"


def _volatile_key_path() -> str:
    # Linux edge target: /dev/shm is tmpfs (evaporates on power loss).
    shm_dir = "/dev/shm"
    if os.path.isdir(shm_dir):
        return os.path.join(shm_dir, "faiss.key")

    # Dev fallback (non-Linux): local tmp file.
    return os.path.join("data", "faiss.key.tmp")


class FaissIndexRef:
    """Thread-safe mutable reference to a FAISS index + student map."""

    def __init__(self, index=None, student_map: dict | None = None):
        self._lock = threading.Lock()
        self.index = index
        self.student_map = student_map or {}

    def swap(self, new_index, new_map: dict):
        with self._lock:
            self.index = new_index
            self.student_map = new_map

    def get(self):
        with self._lock:
            return self.index, self.student_map


class SyncClient:
    """Periodically syncs timetable schedule and FAISS index from central server."""

    def __init__(self, config: dict, faiss_index_ref: FaissIndexRef, api_key: str = ""):
        self._timetable_cfg = config.get("timetable", {})
        self._faiss_sync_cfg = config.get("faiss_sync", {})
        self._faiss_cfg = config.get("faiss", {})
        self._api_key = api_key
        self._faiss_index_ref = faiss_index_ref
        self._current_schedule = None
        self._running = True

    def start(self):
        if self._timetable_cfg.get("sync_enabled", False):
            t = threading.Thread(
                target=self._timetable_loop, daemon=True, name="timetable-sync"
            )
            t.start()
            logger.info(
                "Timetable sync thread started (interval=%ds)",
                self._timetable_cfg.get("sync_interval_sec", 300),
            )
        if self._faiss_sync_cfg.get("sync_enabled", False):
            t = threading.Thread(
                target=self._faiss_loop, daemon=True, name="faiss-sync"
            )
            t.start()
            logger.info(
                "FAISS sync thread started (interval=%ds)",
                self._faiss_sync_cfg.get("sync_interval_sec", 600),
            )

            # X-1 fix: also start pub/sub subscriber for immediate push-based updates.
            # The poll loop above remains as a backstop for missed pub/sub messages.
            redis_url = self._faiss_sync_cfg.get("redis_url", "")
            if redis_url:
                ps_thread = threading.Thread(
                    target=self._faiss_pubsub_loop,
                    args=(redis_url,),
                    daemon=True,
                    name="faiss-pubsub",
                )
                ps_thread.start()
                logger.info(
                    "FAISS pub/sub subscriber started (channel=%s)",
                    _FAISS_UPDATE_CHANNEL,
                )

    def stop(self):
        self._running = False

    @property
    def current_schedule(self) -> dict | None:
        return self._current_schedule

    def get_section_key(self) -> str:
        return self._faiss_cfg.get("section_key", "")

    def _headers(self) -> dict:
        h = {"Accept": "application/json"}
        if self._api_key:
            h["X-API-Key"] = self._api_key
        return h

    def _fetch_and_store_faiss_key(self, key_url: str) -> str | None:
        """Fetch AES key from central and persist to volatile location."""
        try:
            req = urllib.request.Request(key_url, headers=self._headers())
            with urllib.request.urlopen(req, timeout=10) as resp:  # nosec B310
                payload = json.loads(resp.read())

            key_hex = payload.get("key", "")
            key = bytes.fromhex(key_hex)
            if len(key) != 32:
                raise ValueError(f"Invalid key length: expected 32, got {len(key)}")

            key_path = _volatile_key_path()
            os.makedirs(os.path.dirname(key_path), exist_ok=True)
            with open(key_path, "wb") as f:
                f.write(key)

            try:
                os.chmod(key_path, 0o400)
            except Exception:
                pass

            logger.info("FAISS decryption key stored in volatile path: %s", key_path)
            return key_path
        except Exception as exc:
            logger.warning("Failed to fetch/store FAISS key: %s", exc)
            return None

    def _timetable_loop(self):
        interval = self._timetable_cfg.get("sync_interval_sec", 300)
        url = self._timetable_cfg.get("sync_url", "")
        dept = self._timetable_cfg.get("department", "")
        year = self._timetable_cfg.get("year", 2)
        section = self._timetable_cfg.get("section", "A")

        full_url = f"{url}?department={dept}&year={year}&section={section}"

        while self._running:
            try:
                req = urllib.request.Request(full_url, headers=self._headers())
                with urllib.request.urlopen(req, timeout=10) as resp:  # nosec B310
                    data = json.loads(resp.read())
                    self._current_schedule = data
                    logger.info(
                        "Timetable synced: %d periods", len(data.get("periods", []))
                    )
            except Exception as e:
                logger.warning("Timetable sync failed: %s", e)
            time.sleep(interval)

    def _faiss_loop(self):
        interval = self._faiss_sync_cfg.get("sync_interval_sec", 600)
        index_url = self._faiss_sync_cfg.get("sync_url", "")
        map_url = self._faiss_sync_cfg.get("student_map_url", "")
        key_url = self._faiss_sync_cfg.get("key_url", "")
        encryption_enabled = bool(self._faiss_sync_cfg.get("encryption_enabled", False))
        # edge_config.yaml faiss_sync.section_index_base_url example:
        # "https://central/api/faiss/sections"
        base_url = self._faiss_sync_cfg.get("section_index_base_url", "")
        checksum_path = self._faiss_sync_cfg.get(
            "sync_checksum_path", "data/faiss_checksum.sha256"
        )
        index_path = self._faiss_cfg.get("index_path", "data/faiss_index.bin")
        map_path = self._faiss_cfg.get("student_map_path", "data/student_map.json")

        jitter = random.uniform(0, 90)
        logger.info("FAISS sync startup jitter: sleeping %.1fs", jitter)
        time.sleep(jitter)

        while self._running:
            try:
                section_key = self.get_section_key()
                checksum_url = ""
                if section_key and base_url:
                    base = base_url.rstrip("/")
                    if encryption_enabled:
                        index_url = f"{base}/{section_key}.enc"
                        map_url = f"{base}/{section_key}_map.enc"
                    else:
                        index_url = f"{base}/{section_key}.faiss"
                        map_url = f"{base}/{section_key}_map.json"
                    checksum_url = f"{base}/{section_key}.sha256"

                if encryption_enabled and key_url:
                    self._fetch_and_store_faiss_key(key_url)

                old_checksum = ""
                if os.path.exists(checksum_path):
                    with open(checksum_path) as f:
                        old_checksum = f.read().strip()

                remote_checksum = ""
                if checksum_url:
                    try:
                        req_cs = urllib.request.Request(
                            checksum_url, headers=self._headers()
                        )
                        with urllib.request.urlopen(req_cs, timeout=10) as resp_cs:  # nosec B310
                            remote_checksum = resp_cs.read().decode("utf-8").strip()
                    except Exception as e:
                        logger.warning(
                            "Checksum fetch failed, falling back to index download: %s",
                            e,
                        )

                if remote_checksum and remote_checksum == old_checksum:
                    logger.debug("FAISS index unchanged by remote checksum, skipping.")
                    time.sleep(interval)
                    continue

                # Download index
                req = urllib.request.Request(
                    index_url,
                    headers={**self._headers(), "Accept": "application/octet-stream"},
                )
                with urllib.request.urlopen(req, timeout=30) as resp:  # nosec B310
                    index_bytes = resp.read()

                new_checksum = hashlib.sha256(index_bytes).hexdigest()

                if remote_checksum and new_checksum != remote_checksum:
                    logger.error(
                        "FAISS index download corrupted: expected %s got %s",
                        remote_checksum,
                        new_checksum,
                    )
                    time.sleep(interval)
                    continue

                if new_checksum == old_checksum:
                    logger.debug("FAISS index unchanged, skipping.")
                    time.sleep(interval)
                    continue

                # Atomic write index payload (.bin or .enc based on configured path)
                _dir = os.path.dirname(index_path)
                if _dir:
                    os.makedirs(_dir, exist_ok=True)
                tmp_path = index_path + ".tmp"
                with open(tmp_path, "wb") as f:
                    f.write(index_bytes)
                os.replace(tmp_path, index_path)

                # Download student map payload (.json or .enc based on configured path)
                req2 = urllib.request.Request(map_url, headers=self._headers())
                with urllib.request.urlopen(req2, timeout=10) as resp2:  # nosec B310
                    map_data = resp2.read()

                if not encryption_enabled:
                    try:
                        parsed_map = json.loads(map_data.decode("utf-8"))
                        self._validate_student_map_contract(parsed_map)
                    except Exception as exc:
                        logger.error("Student map contract validation failed: %s", exc)
                        time.sleep(interval)
                        continue

                tmp_map = map_path + ".tmp"
                _dir = os.path.dirname(map_path)
                if _dir:
                    os.makedirs(_dir, exist_ok=True)
                with open(tmp_map, "wb") as f:
                    f.write(map_data)
                os.replace(tmp_map, map_path)

                # Optional in-memory swap for plain artifacts only. Encrypted artifacts
                # are loaded by FAISSIndex.load() through secure decrypt path.
                if not encryption_enabled:
                    try:
                        import faiss

                        new_index = faiss.read_index(index_path)
                        self._faiss_index_ref.swap(
                            new_index, json.loads(map_data.decode("utf-8"))
                        )
                        logger.info(
                            "FAISS index updated: %d vectors, checksum=%s",
                            new_index.ntotal,
                            new_checksum[:12],
                        )
                    except ImportError:
                        logger.warning("faiss not installed — index saved to disk only")
                else:
                    logger.info(
                        "Encrypted FAISS artifacts updated: checksum=%s",
                        new_checksum[:12],
                    )

                # Save checksum
                _dir = os.path.dirname(checksum_path)
                if _dir:
                    os.makedirs(_dir, exist_ok=True)
                with open(checksum_path, "w") as f:
                    f.write(new_checksum)

            except Exception as e:
                logger.warning("FAISS sync failed: %s", e)

            time.sleep(interval)

    def _faiss_pubsub_loop(self, redis_url: str) -> None:
        """
        X-1 fix: Subscribe to the Redis 'faiss_update' channel published by enrollment.py.

        When a new enrollment message arrives, immediately trigger a FAISS re-sync
        instead of waiting up to 10 minutes for the poll cycle.

        Root cause of the original gap (RC-4): enrollment.py published to 'faiss_update'
        but no subscriber existed on the edge node, so the pub/sub was silently dropped.
        The poll loop (600s) was the only mechanism — 10-minute lag after every enrollment.

        Reconnects automatically with exponential backoff on connection failure.
        """
        try:
            import redis as _redis
        except ImportError:
            logger.warning(
                "redis-py not installed — FAISS pub/sub subscriber disabled. "
                "Edge will rely on poll-based sync only."
            )
            return

        backoff = 5.0
        max_backoff = 120.0

        while self._running:
            try:
                client = _redis.Redis.from_url(
                    redis_url,
                    decode_responses=True,
                    socket_connect_timeout=5,
                    socket_timeout=5,
                )
                pubsub = client.pubsub()
                pubsub.subscribe(_FAISS_UPDATE_CHANNEL)
                logger.info(
                    "FAISS pub/sub: subscribed to channel '%s' at %s",
                    _FAISS_UPDATE_CHANNEL,
                    redis_url,
                )
                backoff = 5.0  # reset backoff on successful connect

                for message in pubsub.listen():
                    if not self._running:
                        break
                    if message["type"] != "message":
                        continue

                    try:
                        payload = json.loads(message["data"])
                        action = payload.get("action", "")
                        student_id = payload.get("student_id", "?")
                        logger.info(
                            "FAISS pub/sub: received '%s' event for student=%s — triggering immediate re-sync",
                            action,
                            student_id,
                        )
                    except Exception:
                        logger.debug(
                            "FAISS pub/sub: non-JSON message received, triggering re-sync anyway"
                        )

                    # Trigger immediate FAISS re-sync (runs the same poll logic once)
                    try:
                        self._run_faiss_sync_once()
                    except Exception as sync_exc:
                        logger.warning(
                            "FAISS pub/sub triggered sync failed: %s", sync_exc
                        )

            except Exception as exc:
                logger.warning(
                    "FAISS pub/sub connection error (%s) — retrying in %.0fs",
                    exc,
                    backoff,
                )
                time.sleep(backoff)
                backoff = min(backoff * 2, max_backoff)

    def _run_faiss_sync_once(self) -> None:
        """
        X-1 helper: run one FAISS sync iteration (same logic as _faiss_loop body).
        Called by pub/sub handler for immediate on-demand sync.
        """
        index_url = self._faiss_sync_cfg.get("sync_url", "")
        map_url = self._faiss_sync_cfg.get("student_map_url", "")
        key_url = self._faiss_sync_cfg.get("key_url", "")
        encryption_enabled = bool(self._faiss_sync_cfg.get("encryption_enabled", False))
        base_url = self._faiss_sync_cfg.get("section_index_base_url", "")
        checksum_path = self._faiss_sync_cfg.get(
            "sync_checksum_path", "data/faiss_checksum.sha256"
        )
        index_path = self._faiss_cfg.get("index_path", "data/faiss_index.bin")
        map_path = self._faiss_cfg.get("student_map_path", "data/student_map.json")

        section_key = self.get_section_key()
        if section_key and base_url:
            base = base_url.rstrip("/")
            if encryption_enabled:
                index_url = f"{base}/{section_key}.enc"
                map_url = f"{base}/{section_key}_map.enc"
            else:
                index_url = f"{base}/{section_key}.faiss"
                map_url = f"{base}/{section_key}_map.json"

        if encryption_enabled and key_url:
            self._fetch_and_store_faiss_key(key_url)

        if not index_url:
            logger.debug("_run_faiss_sync_once: no index_url configured, skipping")
            return

        # Download and validate (no checksum skip in immediate mode — always pull fresh)
        req = urllib.request.Request(
            index_url, headers={**self._headers(), "Accept": "application/octet-stream"}
        )
        with urllib.request.urlopen(req, timeout=30) as resp:  # nosec B310
            index_bytes = resp.read()

        new_checksum = hashlib.sha256(index_bytes).hexdigest()
        old_checksum = ""
        if os.path.exists(checksum_path):
            with open(checksum_path) as f:
                old_checksum = f.read().strip()

        if new_checksum == old_checksum:
            logger.debug("_run_faiss_sync_once: checksum unchanged, skipping write")
            return

        # Atomic write
        _dir = os.path.dirname(index_path)
        if _dir:
            os.makedirs(_dir, exist_ok=True)
        tmp_path = index_path + ".tmp"
        with open(tmp_path, "wb") as f:
            f.write(index_bytes)
        os.replace(tmp_path, index_path)

        req2 = urllib.request.Request(map_url, headers=self._headers())
        with urllib.request.urlopen(req2, timeout=10) as resp2:  # nosec B310
            map_data = resp2.read()

        if not encryption_enabled:
            parsed_map = json.loads(map_data.decode("utf-8"))
            self._validate_student_map_contract(parsed_map)

        tmp_map = map_path + ".tmp"
        _mdir = os.path.dirname(map_path)
        if _mdir:
            os.makedirs(_mdir, exist_ok=True)
        with open(tmp_map, "wb") as f:
            f.write(map_data)
        os.replace(tmp_map, map_path)

        if not encryption_enabled:
            try:
                import faiss

                new_index = faiss.read_index(index_path)
                self._faiss_index_ref.swap(
                    new_index, json.loads(map_data.decode("utf-8"))
                )
                logger.info(
                    "FAISS pub/sub sync complete: %d vectors, checksum=%s",
                    new_index.ntotal,
                    new_checksum[:12],
                )
            except ImportError:
                logger.warning("faiss not installed — index saved to disk only")
        else:
            logger.info(
                "FAISS pub/sub encrypted sync complete: checksum=%s", new_checksum[:12]
            )

        # Save new checksum
        _cdir = os.path.dirname(checksum_path)
        if _cdir:
            os.makedirs(_cdir, exist_ok=True)
        with open(checksum_path, "w") as f:
            f.write(new_checksum)

    @staticmethod
    def _validate_student_map_contract(student_map) -> None:
        if isinstance(student_map, list):
            return
        if not isinstance(student_map, dict):
            raise ValueError("student_map must be list or envelope object")
        if int(student_map.get("schema_version", 0)) < 1:
            raise ValueError("student_map envelope missing schema_version >= 1")
        if int(student_map.get("embedding_dim", 0) or 0) <= 0:
            raise ValueError("student_map envelope missing embedding_dim")
        students = student_map.get("students")
        if not isinstance(students, list):
            raise ValueError("student_map envelope missing students[]")
