"""Implementation of the `get_library_item` MCP tool.

Reference: implementation plan section 11.2.

MVP implementation (as specified):
  1. First check an in-memory cache from recent `search_library` calls.
  2. If not found, run a targeted search by identifier or title when possible.
  3. Return the normalized record with public availability if present.
"""

from __future__ import annotations

from ub_library_mcp.onesearch.client import OneSearchClient, OneSearchError
from ub_library_mcp.onesearch.normalize import normalize_record
from ub_library_mcp.onesearch.types import GetLibraryItemInput, NormalizedRecord, ToolError
from ub_library_mcp.record_cache import RecordCache


async def get_library_item(
    input: GetLibraryItemInput,
    *,
    client: OneSearchClient,
    cache: RecordCache,
) -> NormalizedRecord | ToolError:
    if not input.record_id or not input.record_id.strip():
        return ToolError(error="invalid_record_id", detail="record_id must not be empty.")

    cached = cache.get(input.record_id)
    if cached is not None:
        return cached

    try:
        raw = await client.lookup_record(
            input.record_id,
            include_availability=input.include_availability,
        )
    except OneSearchError as exc:
        return ToolError(error="onesearch_request_failed", detail=str(exc))

    docs = raw.get("docs") or []
    if not docs:
        return ToolError(
            error="not_found",
            detail=f"No record found for id {input.record_id!r}.",
        )

    record = normalize_record(docs[0], include_availability=input.include_availability)
    cache.store_many([record])
    return record
