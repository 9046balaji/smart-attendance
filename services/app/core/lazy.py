"""Deferred imports for heavy third-party libraries.

Why this exists
---------------
``import app.main`` pulls in every router, which pulls in every service module,
which imported cv2, faiss, pandas and openpyxl at module scope. Measured in the
api container:

    bare python      13.5 MB
    + cv2           +38.7 MB   0.32s
    + faiss         +36.1 MB   0.32s
    + pandas        +53.9 MB   0.63s
    + openpyxl      +30.6 MB   0.42s

That is ~160 MB and ~1.7s of startup paid by *every* uvicorn worker, whether or
not it ever serves an enrollment or builds a report. With ``--workers 4`` the
same libraries are resident four times over.

``lazy_import`` returns a proxy that behaves like the module but does not
actually import anything until the first attribute access. Call sites are
unchanged — ``cv2 = lazy_import("cv2")`` keeps every ``cv2.imdecode(...)``
working — so this is a drop-in replacement for the module-level import.

Caveats
-------
* Only attribute access triggers the import. ``isinstance(x, cv2.Something)``
  is fine; ``import cv2`` elsewhere still imports eagerly, as it should.
* Static type checkers see ``Any``. That is the trade being made deliberately:
  these are dynamically-typed C extension modules whose stubs add little.
* The proxy is not for first-party modules. Use it only for heavyweight
  third-party packages, where the import cost is the thing being avoided.
"""

from __future__ import annotations

import importlib
import threading
from types import ModuleType
from typing import Any

__all__ = ["lazy_import", "lazy_callable"]

# Guards concurrent first-touch. Two workers racing on the same proxy would
# otherwise both run the import; importlib is itself thread-safe, but the
# _module assignment below should happen exactly once.
_LOCK = threading.RLock()


class _LazyModule(ModuleType):
    """Stand-in for a module that imports it on first attribute access."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self._lazy_name = name
        self._lazy_module: ModuleType | None = None

    def _resolve(self) -> ModuleType:
        module = self._lazy_module
        if module is None:
            with _LOCK:
                module = self._lazy_module
                if module is None:
                    module = importlib.import_module(self._lazy_name)
                    self._lazy_module = module
        return module

    def __getattr__(self, attr: str) -> Any:
        # __getattr__ only fires for names not found normally, so the private
        # attributes set in __init__ never reach here and cannot recurse.
        return getattr(self._resolve(), attr)

    def __dir__(self) -> list[str]:
        return dir(self._resolve())

    @property
    def is_loaded(self) -> bool:
        """True once the real module has actually been imported."""
        return self._lazy_module is not None


def lazy_import(name: str) -> Any:
    """Return a proxy for module `name`, imported on first attribute access.

    >>> cv2 = lazy_import("cv2")      # nothing imported yet
    >>> cv2.imdecode(...)             # cv2 imported here, once
    """
    return _LazyModule(name)


class _LazyCallable:
    """Defers `from <module> import <name>` for a single callable."""

    def __init__(self, module: str, attr: str) -> None:
        self._module = module
        self._attr = attr
        self._resolved: Any = None

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        target = self._resolved
        if target is None:
            with _LOCK:
                target = self._resolved
                if target is None:
                    target = getattr(importlib.import_module(self._module), self._attr)
                    self._resolved = target
        return target(*args, **kwargs)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        state = "loaded" if self._resolved is not None else "deferred"
        return f"<lazy {self._module}.{self._attr} ({state})>"


def lazy_callable(module: str, attr: str) -> Any:
    """Defer a single imported callable, e.g. `openpyxl.load_workbook`.

    Use when the original was `from openpyxl import load_workbook` and the name
    is only ever called, never subclassed or used in isinstance checks.
    """
    return _LazyCallable(module, attr)
