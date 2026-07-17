from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup

DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")


def parse_nav_page(html: str) -> list[dict[str, Any]]:
    """Parse historical NAV page HTML into a list of NAV records.

    Handles both regular funds (unit_nav, accumulated_nav, daily_growth_rate)
    and money-market funds (income_per_10000, seven_day_annualized).
    """
    soup = BeautifulSoup(html, "lxml")
    records: list[dict[str, Any]] = []

    # Try table-based layout first
    table = soup.find("table")
    if table:
        for row in table.find_all("tr")[1:]:  # skip header
            cells = row.find_all(["td", "th"])
            record = _parse_nav_row([c.get_text(strip=True) for c in cells])
            if record:
                records.append(record)
        return records

    # Fallback: list-based layout with date + value pairs
    text_blocks = soup.get_text("\n", strip=True).split("\n")
    i = 0
    while i < len(text_blocks) - 1:
        if DATE_PATTERN.match(text_blocks[i]):
            record = _parse_nav_pair(text_blocks[i], text_blocks[i + 1 : i + 4])
            if record:
                records.append(record)
        i += 1

    return records


def _parse_nav_row(cells: list[str]) -> dict[str, Any] | None:
    if len(cells) < 2:
        return None
    date = cells[0]
    if not DATE_PATTERN.match(date):
        return None

    record: dict[str, Any] = {"nav_date": date}

    # Money-market: look for 万份收益 or 七日年化
    if "万份" in cells[1] or "七日" in cells[1]:
        # The cells may be label-value pairs
        for j in range(1, len(cells) - 1):
            if "万份收益" in cells[j]:
                record["income_per_10000"] = _parse_num(cells[j + 1])
            elif "七日年化" in cells[j]:
                record["seven_day_annualized"] = _parse_num(cells[j + 1])
        return record

    # Regular fund
    if len(cells) >= 2:
        record["unit_nav"] = _parse_num(cells[1])
    if len(cells) >= 3:
        record["accumulated_nav"] = _parse_num(cells[2])
    if len(cells) >= 4:
        record["daily_growth_rate"] = _parse_num(cells[3])
    return record


def _parse_nav_pair(date: str, following: list[str]) -> dict[str, Any] | None:
    record: dict[str, Any] = {"nav_date": date}
    if len(following) >= 1:
        val = _parse_num(following[0])
        if val is not None:
            record["unit_nav"] = val
    if len(following) >= 2:
        val = _parse_num(following[1])
        if val is not None:
            record["accumulated_nav"] = val
    return record if len(record) > 1 else None


def _parse_num(text: str) -> float | None:
    try:
        return float(text.replace(",", "").replace("%", ""))
    except (ValueError, AttributeError):
        return None
