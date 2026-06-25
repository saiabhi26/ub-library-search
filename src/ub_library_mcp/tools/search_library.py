"""Implementation of the `search_library` MCP tool.

Reference: implementation plan section 11.1.

Notes from the spec:
  - Default `includeAvailability=true`.
  - When true, omit `skipDelivery=Y`.
  - When false, add `skipDelivery=Y` for faster metadata-only searches.

This module also populates the shared in-memory record cache used by
`get_library_item` (section 11.2: "First check an in-memory cache from
recent `search_library` calls.").
"""

from __future__ import annotations

from ub_library_mcp.onesearch.client import OneSearchClient, OneSearchError
from ub_library_mcp.onesearch.normalize import normalize_response
from ub_library_mcp.onesearch.types import SearchLibraryInput, SearchLibraryOutput, ToolError
from ub_library_mcp.record_cache import RecordCache


async def search_library(
    input: SearchLibraryInput,
    *,
    client: OneSearchClient,
    cache: RecordCache,
) -> SearchLibraryOutput | ToolError:
    """Searches OneSearch and returns normalized results.

    Test 13.4 requirements:
      - returns <= requested limit;
      - empty query is rejected (enforced by `SearchLibraryInput.query` min_length=1,
        and re-checked here defensively);
      - limit is capped (enforced by `SearchLibraryInput.limit` le=50, and by
        the params builder's hard clamp);
      - network failure returns a clean error;
      - results include `oneSearchRecordUrl`.
    """
    if not input.query or not input.query.strip():
        return ToolError(error="invalid_query", detail="Query must not be empty.")

    try:
        raw = await client.search(
            query=input.query,
            field=input.field,
            scope=input.scope,
            limit=input.limit,
            offset=input.offset,
            sort=input.sort,
            include_availability=input.include_availability,
            filters=input.filters,
        )
    except OneSearchError as exc:
        return ToolError(error="onesearch_request_failed", detail=str(exc))

    normalized = normalize_response(
        raw,
        query=input.query,
        offset=input.offset,
        limit=input.limit,
        include_availability=input.include_availability,
        scope=input.scope,
    )

    output = SearchLibraryOutput.model_validate(normalized)

    # Trim defensively in case the upstream API ever returns more than
    # requested for a given limit.
    output.results = output.results[: input.limit]

    cache.store_many(output.results)

    return output
