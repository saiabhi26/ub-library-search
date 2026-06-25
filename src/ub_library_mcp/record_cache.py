"""Simple in-memory cache of normalized records, keyed by record id.

Populated by `search_library` and consulted first by `get_library_item`
(implementation plan section 11.2).
"""

from __future__ import annotations

import time
from typing import Optional

from ub_library_mcp.onesearch.types import NormalizedRecord

DEFAULT_TTL_SECONDS = 300.0
DEFAULT_MAX_ENTRIES = 256


class RecordCache:
    def __init__(self, *, ttl_seconds: float = DEFAULT_TTL_SECONDS, max_entries: int = DEFAULT_MAX_ENTRIES):
        self._ttl = ttl_seconds
        self._max_entries = max_entries
        self._store: dict[str, tuple[float, NormalizedRecord]] = {}

    def store_many(self, records: list[NormalizedRecord]) -> None:
        for record in records:
            if record.id:
                self._store_one(record.id, record)
            # Also index by mmsId / sourceRecordId so lookups by either
            # identifier style succeed.
            if record.mmsId and record.mmsId != record.id:
                self._store_one(record.mmsId, record)
            if record.sourceRecordId and record.sourceRecordId not in (record.id, record.mmsId):
                self._store_one(record.sourceRecordId, record)

    def _store_one(self, key: str, record: NormalizedRecord) -> None:
        if len(self._store) >= self._max_entries and key not in self._store:
            oldest_key = next(iter(self._store), None)
            if oldest_key is not None:
                self._store.pop(oldest_key, None)
        self._store[key] = (time.monotonic() + self._ttl, record)

    def get(self, key: str) -> Optional[NormalizedRecord]:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, record = entry
        if time.monotonic() > expires_at:
            self._store.pop(key, None)
            return None
        return record
