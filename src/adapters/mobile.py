from __future__ import annotations

from typing import Any

from src.adapters.base import BaseAdapter
from src.crawler import SinaFundClient
from src.parsers.mobile import parse_fund_basic_info
from src.storage.json_writer import JsonWriter
from src.storage.sqlite import SQLiteStore

MOBILE_URL = "https://fund.sina.cn/fund/?"


class MobilePageAdapter(BaseAdapter):
    """Fetches and stores basic fund info from the Sina mobile page."""

    def __init__(self, client: SinaFundClient) -> None:
        super().__init__(client)

    async def fetch_and_store(
        self,
        code: str,
        store: SQLiteStore,
        writer: JsonWriter,
    ) -> dict[str, Any]:
        params = {"code": code}
        raw_body = await self._client.get_text(MOBILE_URL, params=params)

        store.save_raw({
            "fund_code": code,
            "endpoint": "mobile_page",
            "source": "sina_mobile",
            "url": MOBILE_URL,
            "http_status": 200,
            "page": 1,
            "response_body": raw_body,
        })

        info = parse_fund_basic_info(raw_body, code)

        # Map to new schema
        nav_type_map = {"货币型": "money_market", "债券型": "bond"}
        basic_record = {
            "fund_code": info["fund_code"],
            "fund_name": info["fund_name"],
            "fund_type": info["fund_type"],
            "risk_level": info["risk_level"],
            "nav_type": nav_type_map.get(info.get("fund_type", ""), "unit"),
            "status": "active",
        }
        store.upsert_basic(basic_record)
        writer.write_master(code, basic_record)
        return basic_record
