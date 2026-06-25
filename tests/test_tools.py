"""Tests for the MCP tool implementations (implementation plan section 13.4).

These tests use a fake OneSearchClient so they run entirely from fixtures,
with no live network calls (consistent with section 14: "No scraping loops
or bulk downloading.").
"""

from __future__ import annotations

import pytest
from conftest import load_fixture

from ub_library_mcp.onesearch.client import OneSearchError
from ub_library_mcp.onesearch.types import GetLibraryItemInput, SearchLibraryInput, ToolError
from ub_library_mcp.record_cache import RecordCache
from ub_library_mcp.tools.get_library_item import get_library_item
from ub_library_mcp.tools.search_library import search_library


class FakeOneSearchClient:
    """Stand-in for OneSearchClient that returns canned fixture data."""

    def __init__(self, response: dict | None = None, *, raise_error: Exception | None = None):
        self._response = response or {"info": {"total": 0}, "docs": []}
        self._raise_error = raise_error
        self.search_calls: list[dict] = []
        self.lookup_calls: list[dict] = []

    async def search(self, **kwargs):
        self.search_calls.append(kwargs)
        if self._raise_error:
            raise self._raise_error
        return self._response

    async def lookup_record(self, record_id, **kwargs):
        self.lookup_calls.append({"record_id": record_id, **kwargs})
        if self._raise_error:
            raise self._raise_error
        return self._response


@pytest.mark.asyncio
async def test_search_library_returns_le_requested_limit():
    fixture = load_fixture("search_python_books_available.json")
    client = FakeOneSearchClient(response=fixture)
    cache = RecordCache()

    result = await search_library(
        SearchLibraryInput(query="python", limit=1),
        client=client,
        cache=cache,
    )

    assert not isinstance(result, ToolError)
    assert len(result.results) <= 1


@pytest.mark.asyncio
async def test_search_library_rejects_empty_query_via_pydantic():
    with pytest.raises(Exception):
        SearchLibraryInput(query="")


@pytest.mark.asyncio
async def test_search_library_limit_is_capped_by_input_model():
    with pytest.raises(Exception):
        SearchLibraryInput(query="python", limit=999)


@pytest.mark.asyncio
async def test_search_library_network_failure_returns_clean_error():
    client = FakeOneSearchClient(raise_error=OneSearchError("boom"))
    cache = RecordCache()

    result = await search_library(
        SearchLibraryInput(query="python"),
        client=client,
        cache=cache,
    )

    assert isinstance(result, ToolError)
    assert result.error == "onesearch_request_failed"


@pytest.mark.asyncio
async def test_search_library_results_include_one_search_record_url():
    fixture = load_fixture("search_python_books_available.json")
    client = FakeOneSearchClient(response=fixture)
    cache = RecordCache()

    result = await search_library(
        SearchLibraryInput(query="python"),
        client=client,
        cache=cache,
    )

    assert not isinstance(result, ToolError)
    assert all(r.oneSearchRecordUrl for r in result.results)


@pytest.mark.asyncio
async def test_search_library_populates_cache_for_get_library_item():
    fixture = load_fixture("search_python_books_available.json")
    client = FakeOneSearchClient(response=fixture)
    cache = RecordCache()

    await search_library(SearchLibraryInput(query="python"), client=client, cache=cache)

    cached = cache.get("alma990000685930204803")
    assert cached is not None
    assert cached.title == "Python; a study of Delphic myth and its origins"


@pytest.mark.asyncio
async def test_get_library_item_uses_cache_before_network_call():
    fixture = load_fixture("search_python_books_available.json")
    search_client = FakeOneSearchClient(response=fixture)
    cache = RecordCache()
    await search_library(SearchLibraryInput(query="python"), client=search_client, cache=cache)

    lookup_client = FakeOneSearchClient(response={"info": {"total": 0}, "docs": []})
    result = await get_library_item(
        GetLibraryItemInput(record_id="alma990000685930204803"),
        client=lookup_client,
        cache=cache,
    )

    assert not isinstance(result, ToolError)
    assert result.title == "Python; a study of Delphic myth and its origins"
    assert lookup_client.lookup_calls == []  # never hit the network


@pytest.mark.asyncio
async def test_get_library_item_falls_back_to_targeted_lookup_on_cache_miss():
    fixture = load_fixture("search_python_books_available.json")
    client = FakeOneSearchClient(response=fixture)
    cache = RecordCache()

    result = await get_library_item(
        GetLibraryItemInput(record_id="alma990000685930204803"),
        client=client,
        cache=cache,
    )

    assert not isinstance(result, ToolError)
    assert result.title == "Python; a study of Delphic myth and its origins"
    assert len(client.lookup_calls) == 1


@pytest.mark.asyncio
async def test_get_library_item_returns_not_found_error_when_no_docs():
    client = FakeOneSearchClient(response={"info": {"total": 0}, "docs": []})
    cache = RecordCache()

    result = await get_library_item(
        GetLibraryItemInput(record_id="alma_does_not_exist"),
        client=client,
        cache=cache,
    )

    assert isinstance(result, ToolError)
    assert result.error == "not_found"


@pytest.mark.asyncio
async def test_search_library_threads_scope_to_detail_url():
    fixture = load_fixture("search_python_books_available.json")
    client = FakeOneSearchClient(response=fixture)
    cache = RecordCache()

    result = await search_library(
        SearchLibraryInput(query="python", scope="ub_catalog"),
        client=client,
        cache=cache,
    )

    assert not isinstance(result, ToolError)
    assert "search_scope=MyInstitution" in result.results[0].oneSearchRecordUrl


@pytest.mark.asyncio
async def test_get_library_item_network_failure_returns_clean_error():
    client = FakeOneSearchClient(raise_error=OneSearchError("boom"))
    cache = RecordCache()

    result = await get_library_item(
        GetLibraryItemInput(record_id="alma990000685930204803"),
        client=client,
        cache=cache,
    )

    assert isinstance(result, ToolError)
    assert result.error == "onesearch_request_failed"
