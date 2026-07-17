### Task 2: Parsers — Pure Function Layer

**Files:**
- Create: `src/parsers/__init__.py`
- Create: `src/parsers/jsonp.py`
- Create: `src/parsers/mobile.py`
- Create: `src/parsers/nav.py`
- Create: `src/parsers/openapi.py`
- Create: `tests/test_jsonp.py`
- Create: `tests/test_mobile.py`
- Create: `tests/test_nav.py`
- Create: `tests/test_openapi.py`

**Interfaces:**
- Consumes: nothing
- Produces:
  - `parse_json_or_jsonp(text: str) -> Any` in `src/parsers/jsonp.py`
  - `parse_fund_basic_info(html: str, expected_code: str) -> dict` in `src/parsers/mobile.py`
  - `parse_nav_page(html: str) -> list[dict]` in `src/parsers/nav.py`
  - `parse_openapi_nav(data: dict) -> list[dict]` in `src/parsers/openapi.py`
  - `parse_openapi_profile(data: dict) -> dict` in `src/parsers/openapi.py`

- [ ] **Step 1: Write src/parsers/__init__.py**

```python
from src.parsers.jsonp import parse_json_or_jsonp
from src.parsers.mobile import parse_fund_basic_info
from src.parsers.nav import parse_nav_page
from src.parsers.openapi import parse_openapi_nav, parse_openapi_profile

__all__ = [
    "parse_json_or_jsonp",
    "parse_fund_basic_info",
    "parse_nav_page",
    "parse_openapi_nav",
    "parse_openapi_profile",
]
```

- [ ] **Step 2: Write src/parsers/jsonp.py and test**

```python
from __future__ import annotations

import json
import re
from typing import Any

JSONP_PATTERN = re.compile(
    r"^[^(]*\(\s*(.*)\s*\)\s*;?\s*$",
    flags=re.DOTALL,
)


def parse_json_or_jsonp(text: str) -> Any:
    """Parse JSON or JSONP response into a Python object."""
    stripped = text.strip()

    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass

    match = JSONP_PATTERN.match(stripped)
    if not match:
        raise ValueError("response is neither valid JSON nor valid JSONP")

    return json.loads(match.group(1))
```

```python
# tests/test_jsonp.py
import pytest
from src.parsers.jsonp import parse_json_or_jsonp


class TestParseJsonOrJsonp:
    def test_plain_json(self) -> None:
        result = parse_json_or_jsonp('{"a": 1}')
        assert result == {"a": 1}

    def test_jsonp_simple(self) -> None:
        result = parse_json_or_jsonp('callback({"a": 1})')
        assert result == {"a": 1}

    def test_jsonp_with_semicolon(self) -> None:
        result = parse_json_or_jsonp('callback({"a": 1});')
        assert result == {"a": 1}

    def test_jsonp_nested_function_name(self) -> None:
        result = parse_json_or_jsonp('__jp3_callback({"result": {"data": 1}});')
        assert result == {"result": {"data": 1}}

    def test_not_json_or_jsonp(self) -> None:
        with pytest.raises(ValueError, match="neither valid JSON nor valid JSONP"):
            parse_json_or_jsonp("this is just text")

    def test_empty_string(self) -> None:
        with pytest.raises(ValueError):
            parse_json_or_jsonp("")
```

- [ ] **Step 3: Write src/parsers/mobile.py and test**

```python
from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup

FUND_TITLE_PATTERN = re.compile(r"(?P<name>.+?)\s+(?P<code>\d{6})")

KNOWN_TYPES = ["股票型", "混合型", "债券型", "货币型", "指数型", "QDII", "FOF", "REITs"]
KNOWN_RISKS = ["低风险", "中低风险", "中风险", "中高风险", "高风险"]


def parse_fund_basic_info(html: str, expected_code: str) -> dict[str, Any]:
    """Parse basic fund info from Sina mobile page HTML.

    Returns a dict with keys: fund_code, fund_name, fund_type, risk_level.
    Missing fields are None.
    """
    soup = BeautifulSoup(html, "lxml")
    text = soup.get_text(" ", strip=True)

    result: dict[str, Any] = {
        "fund_code": expected_code,
        "fund_name": None,
        "fund_type": None,
        "risk_level": None,
    }

    title_match = FUND_TITLE_PATTERN.search(text)
    if title_match and title_match.group("code") == expected_code:
        result["fund_name"] = title_match.group("name").strip()

    for candidate in KNOWN_TYPES:
        if candidate in text:
            result["fund_type"] = candidate
            break

    for candidate in KNOWN_RISKS:
        if candidate in text:
            result["risk_level"] = candidate
            break

    return result
```

```python
# tests/test_mobile.py
from src.parsers.mobile import parse_fund_basic_info


def test_parse_basic_info() -> None:
    html = """<html><body>
        <h1>华夏成长混合A 000001</h1>
        <div>混合型</div>
        <span>中高风险</span>
    </body></html>"""
    result = parse_fund_basic_info(html, "000001")
    assert result["fund_code"] == "000001"
    assert result["fund_name"] == "华夏成长混合A"
    assert result["fund_type"] == "混合型"
    assert result["risk_level"] == "中高风险"


def test_parse_no_type_found() -> None:
    html = """<html><body>
        <h1>未知基金 999999</h1>
    </body></html>"""
    result = parse_fund_basic_info(html, "999999")
    assert result["fund_code"] == "999999"
    assert result["fund_name"] == "未知基金"
    assert result["fund_type"] is None
    assert result["risk_level"] is None


def test_parse_code_mismatch() -> None:
    """If the HTML contains a different code, don't capture the name."""
    html = """<html><body>
        <h1>华夏成长混合A 000001</h1>
    </body></html>"""
    result = parse_fund_basic_info(html, "999999")
    assert result["fund_name"] is None
```

- [ ] **Step 4: Write src/parsers/nav.py and test**

```python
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
```

```python
# tests/test_nav.py
from src.parsers.nav import parse_nav_page


def test_parse_regular_fund_table() -> None:
    html = """<html><body><table>
        <tr><th>日期</th><th>单位净值</th><th>累计净值</th><th>日增长率</th></tr>
        <tr><td>2026-07-16</td><td>1.5230</td><td>1.4430</td><td>0.12%</td></tr>
        <tr><td>2026-07-15</td><td>1.5210</td><td>1.4410</td><td>-0.05%</td></tr>
    </table></body></html>"""
    records = parse_nav_page(html)
    assert len(records) == 2
    assert records[0]["nav_date"] == "2026-07-16"
    assert records[0]["unit_nav"] == 1.523
    assert records[0]["accumulated_nav"] == 1.443
    assert records[0]["daily_growth_rate"] == 0.12


def test_parse_empty_html() -> None:
    records = parse_nav_page("<html></html>")
    assert records == []


def test_parse_no_table() -> None:
    html = "<html><body><p>暂无数据</p></body></html>"
    records = parse_nav_page(html)
    assert records == []
```

- [ ] **Step 5: Write src/parsers/openapi.py and test**

```python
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

    return {
        "fund_code": result.get("fund_code") or result.get("symbol", ""),
        "fund_name": result.get("fund_name") or result.get("name"),
        "fund_type": result.get("fund_type") or result.get("type"),
        "risk_level": result.get("risk_level"),
    }
```

```python
# tests/test_openapi.py
from src.parsers.openapi import parse_openapi_nav, parse_openapi_profile


def test_openapi_nav() -> None:
    data = {
        "result": {
            "data": [
                {"日期": "2026-07-16", "单位净值": "1.523", "累计净值": "1.443", "日增长率": "0.12"},
                {"日期": "2026-07-15", "单位净值": "1.521", "累计净值": "1.441", "日增长率": "-0.05"},
            ]
        }
    }
    records = parse_openapi_nav(data)
    assert len(records) == 2
    assert records[0]["nav_date"] == "2026-07-16"
    assert records[0]["unit_nav"] == 1.523


def test_openapi_nav_empty() -> None:
    assert parse_openapi_nav({}) == []


def test_openapi_profile() -> None:
    data = {
        "result": {
            "data": [{"fund_code": "000001", "fund_name": "华夏成长混合A", "fund_type": "混合型", "risk_level": "中高风险"}]
        }
    }
    profile = parse_openapi_profile(data)
    assert profile["fund_code"] == "000001"
    assert profile["fund_name"] == "华夏成长混合A"


def test_openapi_profile_empty() -> None:
    assert parse_openapi_profile({}) == {}
```

- [ ] **Step 6: Run all parser tests**

Run: `pytest tests/test_jsonp.py tests/test_mobile.py tests/test_nav.py tests/test_openapi.py -v`
Expected: All tests PASS.

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "feat: add parsers for JSONP, mobile page, NAV page, OpenAPI"
```

---

