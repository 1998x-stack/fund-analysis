from __future__ import annotations

from typing import Any

from src.adapters.base import BaseAdapter
from src.parsers.nav import parse_nav_page
from src.storage.json_writer import JsonWriter
from src.storage.sqlite import SQLiteStore

NAV_URL = "https://stocks.sina.cn/fund/his"


class NavPageAdapter(BaseAdapter):
    """Fetches and stores historical NAV data from Sina NAV page."""

    def __init__(self, client: Any, fund_type: str | None = None) -> None:
        super().__init__(client)
        self._fund_type = fund_type

    async def fetch_and_store(
        self,
        code: str,
        store: SQLiteStore,
        writer: JsonWriter,
    ) -> list[dict[str, Any]]:
        params = {"code": code, "vt": "4"}
        raw_body = await self._client.get_text(NAV_URL, params=params)

        store.save_raw({
            "fund_code": code,
            "endpoint": "nav_page",
            "source": "sina_nav",
            "url": NAV_URL,
            "http_status": 200,
            "page": 1,
            "response_body": raw_body,
        })

        records = parse_nav_page(raw_body, fund_type=self._fund_type)
        for rec in records:
            rec["fund_code"] = code
            rec["source"] = "sina_nav"

        store.upsert_nav(records)
        writer.write_nav(code, records)
        return records
