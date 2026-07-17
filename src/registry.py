from __future__ import annotations

import re
from typing import Any

from src.crawler import SinaFundClient
from src.storage.sqlite import SQLiteStore

FUND_CENTER_URL = "https://money.finance.sina.com.cn/fund_center/"
CODE_PATTERN = re.compile(r"\b(\d{6})\b")


class FundRegistry:
    """Manages the fund code pool.

    Discovers codes from Sina fund center, allows manual seeding,
    and provides iteration over known codes.
    """

    def __init__(self, client: SinaFundClient, store: SQLiteStore) -> None:
        self._client = client
        self._store = store

    async def discover_all(self) -> list[str]:
        """Scrape Sina fund center pages to discover fund codes.

        Returns sorted unique list of discovered codes.
        """
        codes: set[str] = set()

        # Common fund center page paths
        pages = [
            FUND_CENTER_URL,
            f"{FUND_CENTER_URL}nav/default.html",
            f"{FUND_CENTER_URL}nav/all.html",
        ]

        for page_url in pages:
            try:
                html = await self._client.get_text(page_url)
                codes.update(CODE_PATTERN.findall(html))
            except Exception:
                continue

        # Also try NAV center
        try:
            nav_url = "https://stocks.sina.cn/fund/his?code=000001&vt=4"
            html = await self._client.get_text(nav_url)
            # Don't extract codes from NAV pages — they only show one fund
        except Exception:
            pass

        sorted_codes = sorted(codes)
        return sorted_codes

    def seed_codes(self, codes: list[str]) -> int:
        """Manually inject fund codes into the registry.

        Args:
            codes: List of 6-digit fund code strings.

        Returns:
            Number of codes inserted.
        """
        records = [
            {"fund_code": c, "source": "manual_seed", "status": "active"}
            for c in codes
            if len(c) == 6 and c.isdigit()
        ]
        return self._store.upsert_master(records)

    def get_all_codes(self) -> list[str]:
        """Return all known active fund codes from the database."""
        conn = self._store._ensure_open()
        rows = conn.execute(
            "SELECT fund_code FROM fund_master WHERE status = 'active'"
        ).fetchall()
        return [row[0] for row in rows]

    def get_active_codes(self) -> list[str]:
        """Alias for get_all_codes."""
        return self.get_all_codes()
