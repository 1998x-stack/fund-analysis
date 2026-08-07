from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup

TITLE_PATTERN = re.compile(
    r"^(.+?)\((?P<code>\d{6})\)_基金行情_新浪财经_新浪网$"
)
KNOWN_TYPES = ["股票型", "混合型", "债券型", "货币型", "指数型", "QDII", "FOF", "REITs"]
KNOWN_RISKS = ["低风险", "中低风险", "中风险", "中高风险", "高风险"]


def parse_fund_basic_info(html: str, expected_code: str) -> dict[str, Any]:
    """Parse basic fund info from Sina mobile page HTML.

    Returns a dict with keys: fund_code, fund_name, fund_type, risk_level.
    Missing fields are None.
    """
    soup = BeautifulSoup(html, "lxml")

    result: dict[str, Any] = {
        "fund_code": expected_code,
        "fund_name": None,
        "fund_type": None,
        "risk_level": None,
    }

    # Fund name comes from the <title> tag, which has a clean format:
    # "华夏成长混合A(000001)_基金行情_新浪财经_新浪网"
    title = soup.find("title")
    if title and title.string:
        m = TITLE_PATTERN.match(title.string.strip())
        if m and m.group("code") == expected_code:
            name_in_title = title.string.split("(")[0].strip()
            result["fund_name"] = name_in_title

    text = soup.get_text(" ", strip=True)

    for candidate in KNOWN_TYPES:
        if candidate in text:
            result["fund_type"] = candidate
            break

    for candidate in KNOWN_RISKS:
        if candidate in text:
            result["risk_level"] = candidate
            break

    return result
