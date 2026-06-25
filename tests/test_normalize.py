"""Tests for ub_library_mcp.onesearch.normalize (implementation plan section 13.2)."""

from __future__ import annotations

from conftest import load_fixture

from ub_library_mcp.onesearch.normalize import (
    build_one_search_url,
    clean_creator,
    normalize_record,
    normalize_response,
    parse_authors,
    parse_identifiers,
)


def test_extracts_title_from_display_title():
    fixture = load_fixture("search_python_books_available.json")
    doc = fixture["docs"][0]
    record = normalize_record(doc)
    assert record.title == "Python; a study of Delphic myth and its origins"


def test_extracts_authors_from_addata_au():
    fixture = load_fixture("search_python_books_available.json")
    doc = fixture["docs"][0]
    record = normalize_record(doc)
    assert record.authors == ["Fontenrose, Joseph Eddy, 1903-1986"]


def test_falls_back_to_display_creator_when_addata_au_missing():
    addata = {}
    display = {"creator": ["Flanagan, David$$QFlanagan, David"]}
    authors = parse_authors(addata, display)
    assert authors == ["Flanagan, David"]


def test_creator_cleanup_strips_dollar_q_suffix():
    assert clean_creator("Fontenrose, Joseph Eddy$$QFontenrose, Joseph Eddy, 1903-1986") == "Fontenrose, Joseph Eddy"


def test_extracts_year_from_creationdate():
    fixture = load_fixture("search_python_books_available.json")
    doc = fixture["docs"][0]
    record = normalize_record(doc)
    assert record.year == "1974"


def test_extracts_isbn_oclc_lccn():
    fixture = load_fixture("search_python_books_available.json")
    doc = fixture["docs"][0]
    identifiers = parse_identifiers(doc["pnx"]["addata"], doc["pnx"]["display"])
    assert "081960285X" in identifiers.isbn
    assert "9780819602855" in identifiers.isbn
    assert "(ocolc)814394" in identifiers.oclc
    assert "70162299" in identifiers.lccn


def test_handles_missing_optional_arrays():
    doc = {"context": "L", "pnx": {}}
    record = normalize_record(doc)
    assert record.title is None
    assert record.authors == []
    assert record.subjects == []
    assert record.identifiers.isbn == []


def test_handles_completely_missing_pnx_key():
    doc = {"context": "L"}
    record = normalize_record(doc)
    assert record.title is None
    assert record.id is None


def test_builds_one_search_url():
    url = build_one_search_url(record_id="alma990000685930204803", context="L")
    assert url.startswith("https://search.lib.buffalo.edu/discovery/fulldisplay?")
    assert "docid=alma990000685930204803" in url
    assert "context=L" in url
    assert "vid=01SUNY_BUF%3Aeverything" in url or "vid=01SUNY_BUF:everything" in url


def test_normalize_response_top_level_shape():
    fixture = load_fixture("search_python_books_available.json")
    result = normalize_response(fixture, query="python", offset=0, limit=10)
    assert result["query"] == "python"
    assert result["total"] == 23
    assert result["offset"] == 0
    assert result["limit"] == 10
    assert len(result["results"]) == 1


def test_normalize_record_includes_one_search_record_url():
    fixture = load_fixture("search_python_books_available.json")
    doc = fixture["docs"][0]
    record = normalize_record(doc)
    assert record.oneSearchRecordUrl is not None
    assert "alma990000685930204803" in record.oneSearchRecordUrl


def test_normalize_record_detail_url_reflects_scope():
    """Detail URL's vid/search_scope must match the scope actually searched,
    not always default to 'everything' (section 5, section 9)."""
    fixture = load_fixture("search_python_books_available.json")
    doc = fixture["docs"][0]

    everything_record = normalize_record(doc, scope="everything")
    assert "vid=01SUNY_BUF%3Aeverything" in everything_record.oneSearchRecordUrl
    assert "search_scope=UBSUNY" in everything_record.oneSearchRecordUrl

    catalog_record = normalize_record(doc, scope="ub_catalog")
    assert "search_scope=MyInstitution" in catalog_record.oneSearchRecordUrl


def test_normalize_response_passes_scope_through_to_records():
    fixture = load_fixture("search_python_books_available.json")
    result = normalize_response(fixture, query="python", offset=0, limit=10, scope="ub_catalog")
    assert "search_scope=MyInstitution" in result["results"][0].oneSearchRecordUrl
