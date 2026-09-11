"""Process-local registry for heavyweight ML models: load on demand, release when idle.

The problem
-----------
ONNX Runtime sessions are expensive to hold, far beyond the size of the model
file. Measured in the api container for the enrollment pair (det_500m.onnx +
w600k_r50.onnx, 177 MB on disk):

    142.3 MB   after imports
    617.1 MB   after the sessions are built

~475 MB resident per worker, mostly the CPU arena and the ORT_ENABLE_ALL graph
optimisation working set. Photo enrollment is a rare administrative action, so
that memory sat pinned for the lifetime of the process to serve a request that
might arrive once a week — and with `--workers 4`, four times over.

What this does
--------------
Models are built on first use and dropped again once they have gone unused for
`idle_ttl` seconds, so a burst of enrollments is fast and the memory comes back
afterwards. A single background reaper thread per process handles eviction; it
is started lazily on the first registration, so a worker that never touches a
model never starts a thread either.

Notes
-----
* Deliberately process-local. uvicorn workers do not share memory, and an ONNX
  Runtime session is not safe to pass across a fork, so each worker keeps its
  own entry. The win is that idle workers hold nothing.
* Freeing the session returns memory to the allocator, but glibc keeps freed
  arenas mapped, so RSS often does not drop. `malloc_trim(0)` is what actually
  hands the pages back to the OS. It is a glibc-only call; absent elsewhere
  (musl/Alpine, macOS) eviction still frees the heap, RSS just falls later.
* `acquire()` prevents an evict-during-use race: the reaper cannot drop an
  entry that a request is still holding.
"""

from __future__ import annotations

import ctypes
import logging
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator

logger = logging.getLogger(__name__)

__all__ = ["ModelRegistry", "registry"]

_DEFAULT_IDLE_TTL = 600.0  # seconds
_REAPER_INTERVAL = 30.0  # seconds


def _malloc_trim() -> None:
    """Ask glibc to return free heap pages to the OS. No-op where unavailable."""
    try:
        libc = ctypes.CDLL("libc.so.6")
    except OSError:
        return  # not glibc (Alpine/musl, macOS, Windows) — nothing to do
    try:
        libc.malloc_trim(0)
    except (AttributeError, OSError):  # pragma: no cover - platform dependent
        pass


@dataclass
class _Entry:
    loader: Callable[[], Any]
    idle_ttl: float
    value: Any = None
    last_used: float = 0.0
    in_use: int = 0
    lock: threading.Lock = field(default_factory=threading.Lock)


class ModelRegistry:
    """Lazily builds registered models and evicts them once idle."""

    def __init__(self, reaper_interval: float = _REAPER_INTERVAL) -> None:
        self._entries: dict[str, _Entry] = {}
        self._guard = threading.RLock()
        self._reaper: threading.Thread | None = None
        self._reaper_interval = reaper_interval
        self._stop = threading.Event()

    # -- registration ----------------------------------------------------

    def register(
        self,
        key: str,
        loader: Callable[[], Any],
        idle_ttl: float = _DEFAULT_IDLE_TTL,
    ) -> None:
        """Declare a model without loading it.

        `loader` is called at most once per residency period, on the thread that
        first asks for the model. It must be safe to call again after eviction.
        """
        with self._guard:
            if key in self._entries:
                return
            self._entries[key] = _Entry(loader=loader, idle_ttl=idle_ttl)
            self._ensure_reaper()

    # -- access ----------------------------------------------------------

    def get(self, key: str) -> Any:
        """Return the model, loading it if it is not currently resident.

        Blocking and CPU-bound on a cold load (1-5s for an ONNX pair). Callers on
        the event loop must reach this through `asyncio.to_thread`.
        """
        entry = self._entry(key)
        # Fast path: already loaded. Only touches last_used.
        if entry.value is not None:
            entry.last_used = time.monotonic()
            return entry.value

        with entry.lock:
            if entry.value is None:
                started = time.monotonic()
                entry.value = entry.loader()
                logger.info(
                    "model_registry: loaded %r in %.2fs (idle_ttl=%.0fs)",
                    key,
                    time.monotonic() - started,
                    entry.idle_ttl,
                )
            entry.last_used = time.monotonic()
            return entry.value

    @contextmanager
    def acquire(self, key: str) -> Iterator[Any]:
        """Borrow a model for the duration of a block, pinned against eviction.

        Use this rather than `get()` for anything longer than a single call: the
        reaper skips entries with a non-zero borrow count, so a long enrollment
        cannot have its session freed underneath it.
        """
        entry = self._entry(key)
        value = self.get(key)
        with self._guard:
            entry.in_use += 1
        try:
            yield value
        finally:
            with self._guard:
                entry.in_use -= 1
                entry.last_used = time.monotonic()

    # -- eviction --------------------------------------------------------

    def evict(self, key: str, *, force: bool = False) -> bool:
        """Drop a resident model. Returns True if something was freed.

        Refuses to evict a model that is currently borrowed unless `force`.
        """
        entry = self._entries.get(key)
        if entry is None or entry.value is None:
            return False
        with self._guard:
            if entry.in_use and not force:
                return False
        with entry.lock:
            if entry.value is None:
                return False
            entry.value = None
        _malloc_trim()
        logger.info("model_registry: evicted %r after %.0fs idle", key, entry.idle_ttl)
        return True

    def evict_all(self, *, force: bool = False) -> int:
        return sum(1 for k in list(self._entries) if self.evict(k, force=force))

    def stats(self) -> dict[str, dict[str, Any]]:
        """Snapshot for /health and diagnostics — never loads anything."""
        now = time.monotonic()
        return {
            key: {
                "resident": e.value is not None,
                "in_use": e.in_use,
                "idle_seconds": round(now - e.last_used, 1) if e.last_used else None,
                "idle_ttl": e.idle_ttl,
            }
            for key, e in self._entries.items()
        }

    # -- internals -------------------------------------------------------

    def _entry(self, key: str) -> _Entry:
        try:
            return self._entries[key]
        except KeyError:
            raise KeyError(
                f"model {key!r} is not registered; call registry.register() first"
            ) from None

    def _ensure_reaper(self) -> None:
        if self._reaper is not None:
            return
        # daemon=True so a worker shutting down is never held open by the reaper.
        self._reaper = threading.Thread(
            target=self._reap_loop, name="model-registry-reaper", daemon=True
        )
        self._reaper.start()

    def _reap_loop(self) -> None:
        while not self._stop.wait(self._reaper_interval):
            now = time.monotonic()
            for key, entry in list(self._entries.items()):
                if entry.value is None or entry.in_use:
                    continue
                # idle_ttl <= 0 means "pin once loaded" — the opt-out for a
                # dedicated inference instance that would rather keep the model
                # warm than give the memory back.
                if entry.idle_ttl <= 0:
                    continue
                if now - entry.last_used >= entry.idle_ttl:
                    try:
                        self.evict(key)
                    except Exception:  # pragma: no cover - reaper must not die
                        logger.exception("model_registry: eviction of %r failed", key)

    def shutdown(self) -> None:
        """Stop the reaper and free everything. Called from the app lifespan."""
        self._stop.set()
        self.evict_all(force=True)


#: Process-wide singleton. Import this rather than constructing a registry.
registry = ModelRegistry()
