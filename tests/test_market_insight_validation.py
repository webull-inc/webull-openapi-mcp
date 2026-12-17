"""Local validation for market insight / news tools (API-2614).

The direct OpenAPI backend does not reject these inputs, so the tool layer must.
"""
from __future__ import annotations

import asyncio
from unittest.mock import MagicMock

import pytest
from fastmcp import FastMCP

from webull_openapi_mcp.tools.market_data.fundamental import register_extended_fundamental_tools
from webull_openapi_mcp.tools.market_data.news import register_news_tools
from webull_openapi_mcp.tools.market_data.screener import register_extended_screener_tools


def _build():
    mcp = FastMCP("test")
    sdk = MagicMock()
    config = MagicMock()
    config.region_id = "hk"
    audit = MagicMock()
    register_extended_fundamental_tools(mcp, sdk, audit, config)
    register_extended_screener_tools(mcp, sdk, audit, config)
    register_news_tools(mcp, sdk, audit, config)
    return mcp, sdk


def _call(mcp, name, args):
    return asyncio.run(mcp.call_tool(name, args)).content[0].text


# ---- cik required ---------------------------------------------------------

@pytest.mark.parametrize("tool,extra", [
    ("get_institution_holdings", {}),
    ("get_institution_holding_changes", {"position": "OPEN"}),
])
@pytest.mark.parametrize("cik", ["", "   "])
def test_blank_cik_rejected_without_calling_sdk(tool, extra, cik):
    mcp, sdk = _build()
    text = _call(mcp, tool, {"cik": cik, **extra})
    assert text == "Validation error: cik must not be empty"
    assert not sdk.data.fundamentals.get_institution_holdings.called
    assert not sdk.data.fundamentals.get_institution_holding_changes.called


# ---- unusual activities count 1~30 ----------------------------------------

@pytest.mark.parametrize("count", [0, -1, 31, 100])
def test_unusual_activities_count_out_of_range(count):
    mcp, sdk = _build()
    text = _call(mcp, "get_stock_unusual_activities", {"symbol": "NVDA", "count": count})
    assert text == "Validation error: count must be between 1 and 30"
    sdk.data.screener.get_stock_unusual_activities.assert_not_called()


@pytest.mark.parametrize("count", [1, 10, 30])
def test_unusual_activities_count_in_range_calls_sdk(count):
    mcp, sdk = _build()
    sdk.data.screener.get_stock_unusual_activities.return_value = {"data": []}
    _call(mcp, "get_stock_unusual_activities", {"symbol": "NVDA", "count": count})
    assert sdk.data.screener.get_stock_unusual_activities.call_args.kwargs["count"] == count


# ---- economic calendar: date order + 365 day span ----------------------------

def test_calendar_start_after_end_rejected():
    mcp, sdk = _build()
    text = _call(mcp, "get_macroeconomic_calendar", {"start_date": "2026-12-22", "end_date": "2026-12-15"})
    assert text == "Validation error: start_date must not be later than end_date"
    sdk.data.fundamentals.get_economic_calendars.assert_not_called()


def test_calendar_span_366_days_rejected():
    mcp, sdk = _build()
    text = _call(mcp, "get_macroeconomic_calendar", {"start_date": "2026-01-01", "end_date": "2027-01-02"})
    assert text == "Validation error: Date range between start_date and end_date must not exceed 365 days"
    sdk.data.fundamentals.get_economic_calendars.assert_not_called()


@pytest.mark.parametrize("start,end", [
    ("2026-09-22", "2026-12-22"),   # 91 days is fine
    ("2026-01-01", "2027-01-01"),   # exactly 365 days
    ("2026-12-15", "2026-12-15"),   # same day
    ("2026-12-15", None),           # only one side provided
    (None, "2026-12-22"),
    (None, None),
    ("", ""),                        # blank treated as not provided
])
def test_calendar_valid_ranges_call_sdk(start, end):
    mcp, sdk = _build()
    sdk.data.fundamentals.get_economic_calendars.return_value = {"data": []}
    args = {k: v for k, v in (("start_date", start), ("end_date", end)) if v is not None}
    _call(mcp, "get_macroeconomic_calendar", args)
    sdk.data.fundamentals.get_economic_calendars.assert_called_once()


def test_calendar_bad_date_format_rejected():
    mcp, sdk = _build()
    text = _call(mcp, "get_macroeconomic_calendar", {"start_date": "2026/12/01"})
    assert text == "Validation error: start_date must use YYYY-MM-DD format"
    sdk.data.fundamentals.get_economic_calendars.assert_not_called()


# ---- news search: order only (no span limit) ------------------------------

def test_news_search_start_after_end_rejected():
    mcp, sdk = _build()
    text = _call(mcp, "search_news", {"keyword": "Tesla", "start_date": "2026-12-22", "end_date": "2026-12-15"})
    assert text == "Validation error: start_date must not be later than end_date"
    sdk.data.news.get_news_search.assert_not_called()


def test_news_search_long_range_allowed():
    mcp, sdk = _build()
    sdk.data.news.get_news_search.return_value = {"data": []}
    _call(mcp, "search_news", {"keyword": "Tesla", "start_date": "2026-01-01", "end_date": "2026-12-22"})
    sdk.data.news.get_news_search.assert_called_once()
