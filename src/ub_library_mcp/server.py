"""MCP server entrypoint for the UB Library OneSearch MCP server.

Reference: implementation plan section 16.5.

Registers exactly the tools allowed by the project scope (section 11):
  - search_library
  - get_library_item

Explicitly out of scope (section 11.4, 14): login, place_request,
renew_item, get_my_account, get_borrowing_status, get_request_options,
request_scan, interlibrary_loan_action, and any other authenticated action.
This server never sends SAML/session cookies or bearer tokens, and never
registers tools for those actions.

Run with:

    python -m ub_library_mcp.server
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from ub_library_mcp.onesearch.client import OneSearchClient
from ub_library_mcp.onesearch.types import (
    GetLibraryItemInput,
    NormalizedRecord,
    SearchLibraryInput,
    SearchLibraryOutput,
    ToolError,
)
from ub_library_mcp.record_cache import RecordCache
from ub_library_mcp.tools.get_library_item import get_library_item as _get_library_item
from ub_library_mcp.tools.search_library import search_library as _search_library

mcp = FastMCP("ub-library-onesearch")

_client = OneSearchClient()
_cache = RecordCache()


@mcp.tool()
async def search_library(input: SearchLibraryInput) -> SearchLibraryOutput | ToolError:
    """Search UB Library OneSearch for books, articles, journals, and other
    public resources. Returns normalized metadata and, when available,
    public physical availability/location info. Does not require or use
    any login/account credentials.
    """
    return await _search_library(input, client=_client, cache=_cache)


@mcp.tool()
async def get_library_item(
    record_id: str,
    include_availability: bool = True,
) -> NormalizedRecord | ToolError:
    """Retrieve a single library record by its record id (e.g. an Alma
    record id such as 'alma990000685930204803'), using a recent
    search_library cache when possible, otherwise running a targeted
    public lookup.
    """
    return await _get_library_item(
        GetLibraryItemInput(record_id=record_id, include_availability=include_availability),
        client=_client,
        cache=_cache,
    )


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
