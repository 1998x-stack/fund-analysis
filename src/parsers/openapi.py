from __future__ import annotations

from typing import Any


def parse_openapi_nav(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Parse the getNav / getNavcur response from OpenAPI.

    Expects data structure like:
    {"result": {"data": [{"日期": "...", "单位净值": "...", ...}]}}
    or the outer JSONP wrapper already stripped.
    """
    records: list[dict[str, Any]] = []

    # Navigate through result wrapper
    result = data
    if "result" in result:
        result = result["result"]
    if "data" in result:
        items = result["data"]
    elif isinstance(result, list):
        items = result
    else:
        return records

    if not isinstance(items, list):
        return records

    for item in items:
        if not isinstance(item, dict):
            continue
        record = _extract_nav_fields(item)
        if record:
            records.append(record)

    return records


_FIELD_MAP = {
    "日期": "nav_date",
    "单位净值": "unit_nav",
    "累计净值": "accumulated_nav",
    "日增长率": "daily_growth_rate",
    "万份收益": "income_per_10000",
    "七日年化收益率": "seven_day_annualized",
}


def _extract_nav_fields(item: dict[str, Any]) -> dict[str, Any] | None:
    record: dict[str, Any] = {}
    for cn_key, en_key in _FIELD_MAP.items():
        if cn_key in item and item[cn_key] not in (None, ""):
            record[en_key] = _to_float(item[cn_key]) if en_key != "nav_date" else str(item[cn_key])
    return record if "nav_date" in record else None


def _to_float(val: Any) -> float | None:
    try:
        return float(str(val).replace(",", "").replace("%", ""))
    except (ValueError, TypeError):
        return None


def parse_openapi_profile(data: dict[str, Any]) -> dict[str, Any]:
    """Parse fund profile from OpenAPI (tabjjgk endpoint).

    Returns basic info dict with keys: fund_code, fund_name, fund_type, risk_level.
    """
    result = data
    if "result" in result:
        result = result.get("result", {})
    if "data" in result:
        result = result["data"]

    if isinstance(result, list) and len(result) > 0:
        result = result[0]

    if not isinstance(result, dict):
        return {}

    # Check if the result dict has any recognizable fund fields
    known_keys = {"fund_code", "symbol", "fund_name", "name", "fund_type", "type", "risk_level"}
    if not known_keys.intersection(result):
        return {}

    return {
        "fund_code": result.get("fund_code") or result.get("symbol", ""),
        "fund_name": result.get("fund_name") or result.get("name"),
        "fund_type": result.get("fund_type") or result.get("type"),
        "risk_level": result.get("risk_level"),
    }
