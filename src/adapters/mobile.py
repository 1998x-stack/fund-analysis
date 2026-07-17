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

        # Save raw response
        store.save_raw({
            "request_key": f"{code}_mobile",
            "fund_code": code,
            "endpoint_name": "mobile_page",
            "request_url": MOBILE_URL,
            "http_status": 200,
            "content_type": "text/html",
            "response_body": raw_body,
        })

        # Parse and store
        info = parse_fund_basic_info(raw_body, code)
        info["source"] = "sina_mobile"
        store.upsert_master([info])
        writer.write_master(code, info)
        return info
