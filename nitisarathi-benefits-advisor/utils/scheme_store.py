"""
Scheme catalogue, read from data/schemes/*.json (31 central schemes).

One shared, read-only copy is loaded on first use and served to the pipeline
and the /api/schemes endpoints alike, so the chat and the Browse page always
show the same catalogue.
"""
import copy
import glob
import json
import logging
import os
import threading
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

SCHEMES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "schemes")


class SchemeStore:
    """Scheme files loaded once into memory."""

    def __init__(self, directory: str = SCHEMES_DIR):
        self.directory = directory
        self._schemes: Optional[List[Dict[str, Any]]] = None
        self._lock = threading.Lock()

    def _load(self) -> List[Dict[str, Any]]:
        schemes = []
        for path in sorted(glob.glob(os.path.join(self.directory, "*.json"))):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    schemes.append(json.load(f))
            except (OSError, json.JSONDecodeError) as e:
                logger.error("Could not read scheme file %s: %s", path, e)
        logger.info("Loaded %d schemes from %s", len(schemes), self.directory)
        return schemes

    def get_all_schemes(self) -> List[Dict[str, Any]]:
        """All schemes (a copy, so callers can't change the shared catalogue)."""
        with self._lock:
            if self._schemes is None:
                self._schemes = self._load()
        return copy.deepcopy(self._schemes)

    def get_scheme_by_id(self, scheme_id: str) -> Optional[Dict[str, Any]]:
        return next((s for s in self.get_all_schemes() if s.get("scheme_id") == scheme_id), None)

    def invalidate_cache(self) -> None:
        with self._lock:
            self._schemes = None


_shared_store: Optional[SchemeStore] = None


def get_scheme_store() -> SchemeStore:
    """The process-wide scheme store."""
    global _shared_store
    if _shared_store is None:
        _shared_store = SchemeStore()
    return _shared_store
