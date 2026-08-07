from __future__ import annotations

from typing import Any

from src.adapters.base import BaseAdapter
from src.parsers.jsonp import parse_json_or_jsonp
from src.parsers.openapi import parse_openapi_nav, parse_openapi_profile
from src.storage.json_writer import JsonWriter
from src.storage.sqlite import SQLiteStore

OPENAPI_BASE = "https://stock.finance.sina.com.cn/fundInfo/api/openapi.php"

_ENDPOINTS = {
    "profile": ("FundPageInfoService.tabjjgk", {"format": "json"}),
    "dividends": ("FundPageInfoService.tabfh", {"format": "json"}),
    "financials": ("FundPageInfoService.tabcwzb", {"format": "json"}),
    "nav": ("CaihuiFundInfoService.getNav", {"page": "1"}),
}


class OpenAPIAdapter(BaseAdapter):
    """Fetches and stores fund data from Sina's legacy OpenAPI endpoints.

    Each endpoint is independent — exceptions are caught per-endpoint
    so one failing endpoint doesn't block the others.
    """

    async def fetch_and_store(
        self,
        code: str,
        store: SQLiteStore,
        writer: JsonWriter,
    ) -> dict[str, Any]:
        results: dict[str, Any] = {}

        for name, (service, extra_params) in _ENDPOINTS.items():
            params = {"symbol": code, **extra_params}
            url = f"{OPENAPI_BASE}/{service}"

            try:
                raw_body = await self._client.get_text(url, params=params)

                store.save_raw({
                    "fund_code": code,
                    "endpoint": f"openapi_{name}",
                    "source": "sina_openapi",
                    "url": url,
                    "http_status": 200,
                    "page": extra_params.get("page", 1),
                    "response_body": raw_body,
                })

                data = parse_json_or_jsonp(raw_body)

                if name == "profile":
                    profile = parse_openapi_profile(data)
                    store.upsert_basic({
                        "fund_code": code,
                        "fund_name": profile.get("fund_name"),
                        "fund_type": profile.get("fund_type"),
                        "risk_level": profile.get("risk_level"),
                    })
                    results["profile"] = profile

                elif name == "nav":
                    nav_records = parse_openapi_nav(data)
                    for rec in nav_records:
                        rec["fund_code"] = code
                        rec["source"] = "sina_openapi"
                    store.upsert_nav(nav_records)
                    results["nav"] = nav_records

                else:
                    results[name] = data

            except Exception as exc:
                results[name] = {"error": str(exc)}

        return results
