"""Tests for ub_library_mcp.onesearch.availability (implementation plan section 13.3)."""

from __future__ import annotations

from conftest import load_fixture

from ub_library_mcp.onesearch.availability import parse_public_availability


def test_converts_available_status_to_available_physical():
    fixture = load_fixture("search_python_books_available.json")
    doc = fixture["docs"][0]
    availability = parse_public_availability(doc)
    assert availability.status == "available_physical"


def test_extracts_main_location_into_library():
    fixture = load_fixture("search_python_books_available.json")
    doc = fixture["docs"][0]
    availability = parse_public_availability(doc)
    assert availability.locations[0].library == "Lockwood Library"


def test_extracts_sub_location_into_collection():
    fixture = load_fixture("search_python_books_available.json")
    doc = fixture["docs"][0]
    availability = parse_public_availability(doc)
    assert availability.locations[0].collection == "Lockwood Library General Collection"


def test_extracts_call_number():
    fixture = load_fixture("search_python_books_available.json")
    doc = fixture["docs"][0]
    availability = parse_public_availability(doc)
    assert availability.locations[0].callNumber == "GR830.D7 F6 1974"


def test_includes_stack_map_url_as_map_url():
    fixture = load_fixture("search_python_books_available.json")
    doc = fixture["docs"][0]
    availability = parse_public_availability(doc)
    assert availability.locations[0].mapUrl == "https://library.buffalo.edu/use/floor-plans/lockwood.html"


def test_returns_unknown_when_delivery_missing():
    fixture = load_fixture("search_no_delivery.json")
    doc = fixture["docs"][0]
    availability = parse_public_availability(doc, details_url="https://example.com/detail")
    assert availability.status == "unknown"
    assert availability.detailsUrl == "https://example.com/detail"


def test_does_not_expose_request_options():
    fixture = load_fixture("search_python_books_available.json")
    doc = fixture["docs"][0]
    availability = parse_public_availability(doc)
    dumped = availability.model_dump()
    serialized_keys = str(dumped)
    for forbidden in ["request", "renew", "login", "GetIt1", "holdId", "ilsApiId"]:
        assert forbidden not in serialized_keys


def test_online_only_record_classified_as_available_online():
    fixture = load_fixture("search_attention_articles.json")
    doc = fixture["docs"][0]
    availability = parse_public_availability(doc)
    assert availability.status == "available_online"
    assert availability.onlineLinks == ["https://doi.org/10.1234/example.attention.2022"]


def test_summary_is_human_readable():
    fixture = load_fixture("search_python_books_available.json")
    doc = fixture["docs"][0]
    availability = parse_public_availability(doc)
    assert availability.summary is not None
    assert "Lockwood Library" in availability.summary
    assert "GR830.D7 F6 1974" in availability.summary
