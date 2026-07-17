from __future__ import annotations

from typing import Any

from src.adapters.base import BaseAdapter
from src.parsers.nav import parse_nav_page
from src.storage.json_writer import JsonWriter
from src.storage.sqlite import SQLiteStore

NAV_URL = "https://stocks.sina.cn/fund/his"


class NavPageAdapter(BaseAdapter):
    """Fetches and stores historical NAV data from Sina NAV page."""

    async def fetch_and_store(
        self,
        code: str,
        store: SQLiteStore,
        writer: JsonWriter,
    ) -> list[dict[str, Any]]:
        params = {"code": code, "vt": "4"}
        raw_body = await self._client.get_text(NAV_URL, params=params)

        store.save_raw({
            "request_key": f"{code}_nav",
            "fund_code": code,
            "endpoint_name": "nav_page",
            "request_url": NAV_URL,
            "http_status": 200,
            "content_type": "text/html",
            "response_body": raw_body,
        })

        records = parse_nav_page(raw_body)
        for rec in records:
            rec["fund_code"] = code
            rec["source"] = "sina_nav"

        store.upsert_nav(records)
        writer.write_nav(code, records)
        return records
