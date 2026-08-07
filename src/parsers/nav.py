from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup

NAV_LINE_PATTERN = re.compile(
    r"(\d{4}-\d{2}-\d{2})[\s\xa0]+([\d.]+)[\s\xa0]+([\d.]+)"
)


def parse_nav_page(html: str, fund_type: str | None = None) -> list[dict[str, Any]]:
    """Parse historical NAV page HTML into NAV records.

    Parameters:
        html: Full page HTML.
        fund_type: If '货币型', treats second/third columns as
                   income_per_10k and annualized_7d instead of unit/accumulated.

    Returns list of dicts with keys: nav_date, unit_nav, accumulated_nav
    (or income_per_10k, annualized_7d for money market funds).
    """
    soup = BeautifulSoup(html, "lxml")
    records: list[dict[str, Any]] = []

    # Detect money market from the page header text
    is_money_market = False
    if fund_type == "货币型":
        is_money_market = True
    else:
        # Auto-detect: look for money market indicators in the raw HTML
        page_text = soup.get_text(" ", strip=True)
        if "万份收益" in page_text or "七日年化" in page_text:
            is_money_market = True

    msg = soup.find("div", class_="msg")
    if msg:
        raw_html = str(msg)
        br_split = re.split(r"<br\s*/?>", raw_html)

        for line in br_split:
            line_soup = BeautifulSoup(line, "lxml")
            line_text = line_soup.get_text(" ", strip=True)
            line_text = line_text.replace("\xa0", " ").strip()

            m = NAV_LINE_PATTERN.match(line_text)
            if m:
                records.append(
                    _make_money_market_record(m) if is_money_market
                    else _make_unit_record(m)
                )

        if records:
            return records

    table = soup.find("table")
    if table:
        for row in table.find_all("tr")[1:]:
            cells = row.find_all(["td", "th"])
            record = _parse_nav_row(
                [c.get_text(strip=True) for c in cells], is_money_market
            )
            if record:
                records.append(record)
        return records

    text = soup.get_text(" ", strip=True)
    for m in NAV_LINE_PATTERN.finditer(text):
        records.append(
            _make_money_market_record(m) if is_money_market
            else _make_unit_record(m)
        )

    return records


def _make_unit_record(m: re.Match) -> dict[str, Any]:
    return {
        "nav_date": m.group(1),
        "unit_nav": _parse_num(m.group(2)),
        "accumulated_nav": _parse_num(m.group(3)),
    }


def _make_money_market_record(m: re.Match) -> dict[str, Any]:
    return {
        "nav_date": m.group(1),
        "income_per_10k": _parse_num(m.group(2)),
        "annualized_7d": _parse_num(m.group(3)),
    }


def _parse_nav_row(cells: list[str], is_money_market: bool) -> dict[str, Any] | None:
    if len(cells) < 2:
        return None
    date = cells[0]
    if not re.match(r"\d{4}-\d{2}-\d{2}", date):
        return None

    record: dict[str, Any] = {"nav_date": date}

    if is_money_market:
        if len(cells) >= 2:
            record["income_per_10k"] = _parse_num(cells[1])
        if len(cells) >= 3:
            record["annualized_7d"] = _parse_num(cells[2])
    else:
        if len(cells) >= 2:
            record["unit_nav"] = _parse_num(cells[1])
        if len(cells) >= 3:
            record["accumulated_nav"] = _parse_num(cells[2])
        if len(cells) >= 4:
            record["daily_growth_rate"] = _parse_num(cells[3])
    return record


def _parse_num(text: str) -> float | None:
    try:
        return float(text.replace(",", "").replace("%", ""))
    except (ValueError, AttributeError):
        return None
