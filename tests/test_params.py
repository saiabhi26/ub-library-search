"""Tests for ub_library_mcp.onesearch.params (implementation plan section 13.1)."""

from __future__ import annotations

import pytest

from ub_library_mcp.onesearch.params import (
    UnsupportedFieldError,
    build_multi_facets,
    build_query_param,
    build_search_params,
)
from ub_library_mcp.onesearch.types import SearchFilters


def test_builds_q_any_contains_python():
    assert build_query_param("any", "python") == "any,contains,python"


def test_builds_q_isbn_exact():
    assert build_query_param("isbn", "9781491952023") == "isbn,exact,9781491952023"


def test_builds_q_author_maps_to_creator():
    assert build_query_param("author", "flanagan") == "creator,contains,flanagan"


def test_rejects_unsupported_query_field():
    with pytest.raises(UnsupportedFieldError):
        build_query_param("notarealfield", "python")


def test_rejects_empty_query_value():
    with pytest.raises(ValueError):
        build_query_param("any", "   ")


def test_adds_repeated_multi_facets_params():
    filters = SearchFilters(resourceType=["books"], availability=["available_physical"], institution=["4813"])
    facets = build_multi_facets(filters)
    assert "facet_rtype,include,books" in facets
    assert "facet_tlevel,include,available_p" in facets
    assert "facet_institution,include,4813" in facets


def test_rejects_unsupported_resource_type_filter():
    filters = SearchFilters(resourceType=["movies"])
    with pytest.raises(UnsupportedFieldError):
        build_multi_facets(filters)


def test_omits_skip_delivery_when_availability_requested():
    params = build_search_params(query="python", include_availability=True)
    keys = [k for k, _ in params]
    values = dict(params)
    assert "skipDelivery" not in keys
    assert values.get("pcAvailability") == "true"


def test_adds_skip_delivery_when_availability_not_requested():
    params = build_search_params(query="python", include_availability=False)
    params_dict_list = [k for k, v in params if k == "skipDelivery" and v == "Y"]
    assert params_dict_list == ["skipDelivery"]


def test_search_params_include_repeated_multi_facets():
    filters = SearchFilters(resourceType=["books"], availability=["available_physical"])
    params = build_search_params(query="python", filters=filters)
    multi_facet_values = [v for k, v in params if k == "multiFacets"]
    assert "facet_rtype,include,books" in multi_facet_values
    assert "facet_tlevel,include,available_p" in multi_facet_values


def test_search_params_basic_structure():
    params = build_search_params(query="python")
    params_dict = dict(params)
    assert params_dict["inst"] == "01SUNY_BUF"
    assert params_dict["lang"] == "en"
    assert params_dict["q"] == "any,contains,python"
    assert params_dict["tab"] == "EverythingUBSUNY"
    assert params_dict["scope"] == "UBSUNY"
    assert params_dict["vid"] == "01SUNY_BUF:everything"


def test_search_params_rejects_unsupported_scope():
    with pytest.raises(UnsupportedFieldError):
        build_search_params(query="python", scope="not_a_scope")


def test_limit_is_capped_at_50():
    params = build_search_params(query="python", limit=999)
    params_dict = dict(params)
    assert params_dict["limit"] == "50"


def test_limit_floor_is_1():
    params = build_search_params(query="python", limit=0)
    params_dict = dict(params)
    assert params_dict["limit"] == "1"


def test_includes_search_in_fulltext_user_selection_when_availability_requested():
    """Section 3.4 lists searchInFulltextUserSelection=true as part of the
    captured call alongside pcAvailability/rtaLinks/rapido."""
    params = build_search_params(query="python", include_availability=True)
    params_dict = dict(params)
    assert params_dict.get("searchInFulltextUserSelection") == "true"


def test_omits_search_in_fulltext_user_selection_in_metadata_only_mode():
    params = build_search_params(query="python", include_availability=False)
    keys = [k for k, _ in params]
    assert "searchInFulltextUserSelection" not in keys
