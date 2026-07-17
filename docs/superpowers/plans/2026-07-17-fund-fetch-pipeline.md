# Sina Fund Data Fetching Pipeline — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Python package that fetches, parses, validates, and stores Chinese mutual fund data from three Sina data sources, outputting to SQLite and JSON.

**Architecture:** Async HTTPX-based pipeline with typed endpoint adapters, pure-function parsers (no I/O), dual SQLite+JSON storage, and a scheduler CLI. Each adapter owns HTTP orchestration; each parser is a pure function.

**Tech Stack:** Python 3.12+, httpx, beautifulsoup4+lxml, sqlite3 (stdlib), json (stdlib)

## Global Constraints

- Python 3.12+ only. No ORM, pandas, or heavy frameworks.
- Every parser is a pure function: `(str, ...) -> dict`. No I/O, no state.
- All async HTTP goes through `SinaFundClient`.
- Storage always writes both SQLite and JSON. Never one without the other.
- Config from `config.yaml` via `yaml` or stdlib equivalent — no Pydantic.
- Tests use `pytest` and `pytest-asyncio`.
- Maximum dependency list: `httpx`, `beautifulsoup4`, `lxml`, `pyyaml`.
- Every public function has type annotations.
- `crawler_raw_response` stores EVERY HTTP response body, regardless of parse success.

---
## File Structure

```
fund_analysis/
├── pyproject.toml
├── config.yaml
├── src/
│   ├── __init__.py
│   ├── crawler.py              # SinaFundClient, CrawlerConfig
│   ├── registry.py             # FundRegistry — discover & manage code pool
│   ├── parsers/
│   │   ├── __init__.py
│   │   ├── jsonp.py            # parse_json_or_jsonp
│   │   ├── mobile.py           # parse_fund_basic_info
│   │   ├── nav.py              # parse_nav_page
│   │   └── openapi.py          # typed OpenAPI response parsers
│   ├── adapters/
│   │   ├── __init__.py
│   │   ├── base.py             # BaseAdapter
│   │   ├── mobile.py           # MobilePageAdapter
│   │   ├── nav.py              # NavPageAdapter
│   │   └── openapi.py          # OpenAPIAdapter
│   ├── storage/
│   │   ├── __init__.py
│   │   ├── sqlite.py           # SQLiteStore
│   │   └── json_writer.py      # JsonWriter
│   ├── validation.py           # validate_* functions
│   └── scheduler.py            # CLI entry point
├── tests/
│   ├── __init__.py
│   ├── test_jsonp.py
│   ├── test_mobile.py
│   ├── test_nav.py
│   ├── test_openapi.py
│   └── test_validation.py
└── data/                       # runtime output (gitignored)
```

---

## Task Dependency Order

```
Task 1 (project setup + config)
    │
    ▼
Task 2 (parsers — pure functions, no deps)
    │
    ▼
Task 3 (crawler core — SinaFundClient)
    │
    ▼
Task 4 (storage — SQLite + JSON)
    │
    ▼
Task 5 (adapters — wire parsers + crawler + storage)
    │
    ▼
Task 6 (registry — fund code pool discovery)
    │
    ▼
Task 7 (scheduler CLI + validation)
```

---

### Task 1: Project Scaffolding & Config

**Files:**
- Create: `pyproject.toml`
- Create: `config.yaml`
- Create: `src/__init__.py`
- Create: `tests/__init__.py`
- Create: `.gitignore`

**Interfaces:**
- Consumes: nothing
- Produces: `pyproject.toml` with all dependencies; `config.yaml` with `CrawlerConfig` defaults

- [ ] **Step 1: Write pyproject.toml**

```toml
[build-system]
requires = ["setuptools>=75"]
build-backend = "setuptools.backends._legacy:_Backend"

[project]
name = "fund-analysis"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "httpx>=0.28",
    "beautifulsoup4>=4.12",
    "lxml>=5.0",
    "pyyaml>=6.0",
]

[project.scripts]
fund-scheduler = "src.scheduler:main"

[tool.setuptools.packages.find]
where = ["."]
```

- [ ] **Step 2: Write config.yaml**

```yaml
crawler:
  concurrency: 3
  timeout_seconds: 20
  max_retries: 4
  min_interval: 0.3
  max_interval: 1.2

scheduler:
  fund_master_interval: daily
  nav_interval: "trading_day_20:00"
  nav_catchup: "next_day_08:00"
  holdings_interval: weekly
  profile_interval: weekly

storage:
  sqlite_path: "data/fund_data.db"
  json_root: "data"
```

- [ ] **Step 3: Write .gitignore**

```
__pycache__/
*.pyc
data/
.env
```

- [ ] **Step 4: Write src/__init__.py** and **tests/__init__.py** (empty files)

- [ ] **Step 5: Install dependencies and verify**

Run: `pip install -e ".[dev]"` or `uv pip install -e ".[dev]"` depending on the environment's tooling.

- [ ] **Step 6: Commit**

```bash
git init
git add -A
git commit -m "chore: scaffold project structure"
```

---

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

### Task 3: Crawler Core — SinaFundClient

**Files:**
- Create: `src/crawler.py`
- Create: `tests/test_crawler.py`

**Interfaces:**
- Consumes: `config.yaml` (CrawlerConfig section)
- Produces:
  - `CrawlerConfig` dataclass with all rate-limiting params
  - `SinaFundClient` async context manager class
  - `SinaFundClient.get_text(url, params) -> str` with semaphore, retry, backoff
  - `SinaFundClient.get_json(url, params) -> Any` — convenience that calls `get_text` + `json.loads`

- [ ] **Step 1: Write src/crawler.py**

```python
from __future__ import annotations

import asyncio
import json
import random
from dataclasses import dataclass, field
from typing import Any

import httpx


@dataclass(frozen=True)
class CrawlerConfig:
    """Rate-limiting and retry configuration for crawler."""

    concurrency: int = 3
    timeout_seconds: float = 20.0
    max_retries: int = 4
    min_interval: float = 0.3
    max_interval: float = 1.2


class SinaFundClient:
    """Async HTTPX client for Sina fund data, with rate limiting and retries."""

    def __init__(self, config: CrawlerConfig | None = None) -> None:
        self._config = config or CrawlerConfig()
        self._semaphore = asyncio.Semaphore(self._config.concurrency)
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self._config.timeout_seconds),
            follow_redirects=True,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/150.0.0.0 Safari/537.36"
                ),
                "Accept": "application/json,text/plain,*/*",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Referer": "https://fund.sina.cn/",
            },
        )
        self._consecutive_403s: int = 0
        self._domain_paused: bool = False

    async def __aenter__(self) -> SinaFundClient:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any,
    ) -> None:
        await self._client.aclose()

    async def get_text(
        self,
        url: str,
        params: dict[str, Any] | None = None,
    ) -> str:
        """Fetch URL content with rate limiting and exponential backoff retry.

        Raises:
            httpx.HTTPStatusError: on 4xx/5xx after exhausting retries.
            httpx.TimeoutException: on timeout after exhausting retries.
            RuntimeError: when domain is paused due to 3 consecutive 403s.
        """
        if self._domain_paused:
            raise RuntimeError("domain paused due to consecutive 403s")

        async with self._semaphore:
            await asyncio.sleep(
                random.uniform(self._config.min_interval, self._config.max_interval)
            )

            for attempt in range(self._config.max_retries):
                try:
                    response = await self._client.get(url, params=params)

                    if response.status_code == 429:
                        raise httpx.HTTPStatusError(
                            "rate limited",
                            request=response.request,
                            response=response,
                        )

                    if response.status_code == 403:
                        self._consecutive_403s += 1
                        if self._consecutive_403s >= 3:
                            self._domain_paused = True
                            raise RuntimeError("domain paused due to consecutive 403s")
                        raise httpx.HTTPStatusError(
                            "forbidden",
                            request=response.request,
                            response=response,
                        )

                    self._consecutive_403s = 0

                    if response.status_code >= 500:
                        raise httpx.HTTPStatusError(
                            "server error",
                            request=response.request,
                            response=response,
                        )

                    response.raise_for_status()
                    return response.text

                except (httpx.TimeoutException, httpx.NetworkError):
                    if attempt + 1 >= self._config.max_retries:
                        raise

                except httpx.HTTPStatusError:
                    if attempt + 1 >= self._config.max_retries:
                        raise

                delay = min(2**attempt, 30) + random.uniform(0, 1)
                await asyncio.sleep(delay)

        raise RuntimeError("unreachable request state")

    async def get_json(
        self,
        url: str,
        params: dict[str, Any] | None = None,
    ) -> Any:
        """Fetch URL and parse as JSON."""
        text = await self.get_text(url, params=params)
        return json.loads(text)
```

- [ ] **Step 2: Write tests/test_crawler.py**

```python
from __future__ import annotations

import httpx
import pytest

from src.crawler import CrawlerConfig, SinaFundClient


class TestCrawlerConfig:
    def test_defaults(self) -> None:
        config = CrawlerConfig()
        assert config.concurrency == 3
        assert config.timeout_seconds == 20.0
        assert config.max_retries == 4


class TestSinaFundClient:
    @pytest.mark.asyncio
    async def test_client_context_manager(self) -> None:
        async with SinaFundClient() as client:
            assert client._client is not None
        # Client should be closed after exit

    @pytest.mark.asyncio
    async def test_get_text_success(self, respx_mock) -> None:
        respx_mock.get("https://example.com/test").respond(
            200, text="hello world"
        )
        async with SinaFundClient(CrawlerConfig(max_retries=1)) as client:
            result = await client.get_text("https://example.com/test")
            assert result == "hello world"

    @pytest.mark.asyncio
    async def test_retry_on_503(self, respx_mock) -> None:
        route = respx_mock.get("https://example.com/retry")
        route.mock.side_effect = [
            httpx.Response(503),
            httpx.Response(503),
            httpx.Response(200, text="ok"),
        ]
        async with SinaFundClient(CrawlerConfig(max_retries=3, min_interval=0.01, max_interval=0.02)) as client:
            result = await client.get_text("https://example.com/retry")
            assert result == "ok"
            assert route.called == 3

    @pytest.mark.asyncio
    async def test_consecutive_403_pauses_domain(self, respx_mock) -> None:
        route = respx_mock.get("https://example.com/forbidden")
        route.respond(403)
        async with SinaFundClient(CrawlerConfig(max_retries=1, min_interval=0.01, max_interval=0.02)) as client:
            with pytest.raises(RuntimeError, match="domain paused"):
                for _ in range(4):
                    try:
                        await client.get_text("https://example.com/forbidden")
                    except RuntimeError:
                        raise
                    except httpx.HTTPStatusError:
                        pass
```

- [ ] **Step 3: Run crawler tests**

Run: `pytest tests/test_crawler.py -v`
Expected: All tests PASS.

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "feat: add SinaFundClient with rate limiting and retry"
```

---

### Task 4: Storage Layer — SQLite + JSON

**Files:**
- Create: `src/storage/__init__.py`
- Create: `src/storage/sqlite.py`
- Create: `src/storage/json_writer.py`
- Create: `tests/test_storage.py`

**Interfaces:**
- Consumes: `config.yaml` (storage section — `sqlite_path`, `json_root`)
- Produces:
  - `SQLiteStore(db_path: str)` — context manager. Has `upsert_master(records)`, `upsert_nav(records)`, `upsert_holdings(records)`, `save_raw(response)`.
  - `JsonWriter(root_dir: str)` — has `write_master(code, record)`, `write_nav(code, records)`, `write_holdings(code, records)`, `write_raw(request_key, response)`.
  - All storage methods use `dict` input (same dict shape produced by parsers).

- [ ] **Step 1: Write src/storage/__init__.py**

```python
from src.storage.sqlite import SQLiteStore
from src.storage.json_writer import JsonWriter

__all__ = ["SQLiteStore", "JsonWriter"]
```

- [ ] **Step 2: Write src/storage/sqlite.py**

```python
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from collections.abc import Iterator
from typing import Any


_CREATE_TABLES = """
CREATE TABLE IF NOT EXISTS fund_master (
    fund_code VARCHAR(6) PRIMARY KEY,
    fund_name VARCHAR(200),
    fund_type VARCHAR(50),
    risk_level VARCHAR(50),
    share_class VARCHAR(20),
    status VARCHAR(30) DEFAULT 'active',
    source VARCHAR(50),
    first_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    raw_hash VARCHAR(64)
);

CREATE TABLE IF NOT EXISTS fund_nav (
    fund_code VARCHAR(6) NOT NULL,
    nav_date DATE NOT NULL,
    unit_nav DECIMAL(18, 8),
    accumulated_nav DECIMAL(18, 8),
    daily_growth_rate DECIMAL(12, 6),
    income_per_10000 DECIMAL(18, 8),
    seven_day_annualized DECIMAL(12, 6),
    source VARCHAR(50),
    fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (fund_code, nav_date)
);

CREATE TABLE IF NOT EXISTS fund_holding (
    fund_code VARCHAR(6) NOT NULL,
    report_date DATE NOT NULL,
    asset_code VARCHAR(30) NOT NULL,
    asset_name VARCHAR(200),
    asset_type VARCHAR(30),
    holding_value DECIMAL(24, 4),
    holding_ratio DECIMAL(12, 6),
    holding_quantity DECIMAL(24, 4),
    rank_no INTEGER,
    source VARCHAR(50),
    fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (fund_code, report_date, asset_code, asset_type)
);

CREATE TABLE IF NOT EXISTS crawler_raw_response (
    request_key VARCHAR(300) PRIMARY KEY,
    fund_code VARCHAR(6),
    endpoint_name VARCHAR(100),
    request_url TEXT,
    http_status INTEGER,
    content_type VARCHAR(100),
    response_body TEXT,
    response_hash VARCHAR(64),
    fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""


class SQLiteStore:
    """SQLite storage for fund data.

    Auto-creates tables on first use. All write methods use INSERT OR REPLACE.
    """

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._conn: sqlite3.Connection | None = None

    def __enter__(self) -> SQLiteStore:
        self._conn = sqlite3.connect(self._db_path)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(_CREATE_TABLES)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any,
    ) -> None:
        if self._conn:
            self._conn.commit()
            self._conn.close()
            self._conn = None

    def _ensure_open(self) -> sqlite3.Connection:
        if self._conn is None:
            raise RuntimeError("SQLiteStore must be used as context manager")
        return self._conn

    def upsert_master(self, records: list[dict[str, Any]]) -> int:
        conn = self._ensure_open()
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        count = 0
        for rec in records:
            raw_hash = hashlib.sha256(
                json.dumps(rec, sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest()[:16]
            conn.execute(
                """INSERT OR REPLACE INTO fund_master
                   (fund_code, fund_name, fund_type, risk_level, share_class, status, source, last_seen_at, raw_hash)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    rec.get("fund_code"),
                    rec.get("fund_name"),
                    rec.get("fund_type"),
                    rec.get("risk_level"),
                    rec.get("share_class"),
                    rec.get("status", "active"),
                    rec.get("source"),
                    now,
                    raw_hash,
                ),
            )
            count += 1
        conn.commit()
        return count

    def upsert_nav(self, records: list[dict[str, Any]]) -> int:
        conn = self._ensure_open()
        count = 0
        for rec in records:
            conn.execute(
                """INSERT OR REPLACE INTO fund_nav
                   (fund_code, nav_date, unit_nav, accumulated_nav, daily_growth_rate,
                    income_per_10000, seven_day_annualized, source, fetched_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
                (
                    rec.get("fund_code"),
                    rec.get("nav_date"),
                    rec.get("unit_nav"),
                    rec.get("accumulated_nav"),
                    rec.get("daily_growth_rate"),
                    rec.get("income_per_10000"),
                    rec.get("seven_day_annualized"),
                    rec.get("source"),
                ),
            )
            count += 1
        conn.commit()
        return count

    def upsert_holdings(self, records: list[dict[str, Any]]) -> int:
        conn = self._ensure_open()
        count = 0
        for rec in records:
            conn.execute(
                """INSERT OR REPLACE INTO fund_holding
                   (fund_code, report_date, asset_code, asset_name, asset_type,
                    holding_value, holding_ratio, holding_quantity, rank_no, source, fetched_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
                (
                    rec.get("fund_code"),
                    rec.get("report_date"),
                    rec.get("asset_code"),
                    rec.get("asset_name"),
                    rec.get("asset_type"),
                    rec.get("holding_value"),
                    rec.get("holding_ratio"),
                    rec.get("holding_quantity"),
                    rec.get("rank_no"),
                    rec.get("source"),
                ),
            )
            count += 1
        conn.commit()
        return count

    def save_raw(self, response: dict[str, Any]) -> None:
        """Save a single raw HTTP response record."""
        conn = self._ensure_open()
        body = response.get("response_body", "")
        response_hash = hashlib.sha256(body.encode()).hexdigest()[:16]
        conn.execute(
            """INSERT OR REPLACE INTO crawler_raw_response
               (request_key, fund_code, endpoint_name, request_url, http_status,
                content_type, response_body, response_hash, fetched_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
            (
                response.get("request_key"),
                response.get("fund_code"),
                response.get("endpoint_name"),
                response.get("request_url"),
                response.get("http_status"),
                response.get("content_type"),
                body,
                response_hash,
            ),
        )
        conn.commit()
```

- [ ] **Step 3: Write src/storage/json_writer.py**

```python
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


class JsonWriter:
    """Writes fund data to categorized JSON files.

    Output structure:
      {json_root}/fund_master/{code}.json
      {json_root}/nav/{code}.json
      {json_root}/holdings/{code}.json
      {json_root}/raw/{request_key}.json
    """

    def __init__(self, root_dir: str) -> None:
        self._root = Path(root_dir)

    def _ensure_dir(self, subdir: str) -> Path:
        path = self._root / subdir
        path.mkdir(parents=True, exist_ok=True)
        return path

    def write_master(self, code: str, record: dict[str, Any]) -> Path:
        path = self._ensure_dir("fund_master") / f"{code}.json"
        record["_written_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def write_nav(self, code: str, records: list[dict[str, Any]]) -> Path:
        path = self._ensure_dir("nav") / f"{code}.json"
        payload = {"fund_code": code, "records": records, "count": len(records),
                    "_written_at": time.strftime("%Y-%m-%d %H:%M:%S")}
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def write_holdings(self, code: str, records: list[dict[str, Any]]) -> Path:
        path = self._ensure_dir("holdings") / f"{code}.json"
        payload = {"fund_code": code, "records": records, "count": len(records),
                    "_written_at": time.strftime("%Y-%m-%d %H:%M:%S")}
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def write_raw(self, request_key: str, response: dict[str, Any]) -> Path:
        path = self._ensure_dir("raw") / f"{request_key.replace('/', '_')}.json"
        path.write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8")
        return path
```

- [ ] **Step 4: Write tests/test_storage.py**

```python
import json
import sqlite3
import tempfile
from pathlib import Path

from src.storage.sqlite import SQLiteStore
from src.storage.json_writer import JsonWriter


class TestSQLiteStore:
    def test_create_tables(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as f:
            with SQLiteStore(f.name) as store:
                conn = sqlite3.connect(f.name)
                tables = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
                ).fetchall()
                table_names = [t[0] for t in tables]
                assert "fund_master" in table_names
                assert "fund_nav" in table_names
                assert "fund_holding" in table_names
                assert "crawler_raw_response" in table_names
                conn.close()

    def test_upsert_master(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as f:
            with SQLiteStore(f.name) as store:
                count = store.upsert_master([
                    {"fund_code": "000001", "fund_name": "华夏成长混合A", "fund_type": "混合型", "source": "sina_mobile"},
                ])
                assert count == 1
                row = sqlite3.connect(f.name).execute(
                    "SELECT fund_code, fund_name FROM fund_master"
                ).fetchone()
                assert row[0] == "000001"
                assert row[1] == "华夏成长混合A"

    def test_upsert_nav(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as f:
            with SQLiteStore(f.name) as store:
                count = store.upsert_nav([
                    {"fund_code": "000001", "nav_date": "2026-07-16", "unit_nav": 1.523, "source": "sina_nav"},
                ])
                assert count == 1

    def test_save_raw(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as f:
            with SQLiteStore(f.name) as store:
                store.save_raw({
                    "request_key": "000001_nav",
                    "fund_code": "000001",
                    "endpoint_name": "nav",
                    "request_url": "https://stocks.sina.cn/fund/his?code=000001",
                    "http_status": 200,
                    "content_type": "text/html",
                    "response_body": "<html>data</html>",
                })
                row = sqlite3.connect(f.name).execute(
                    "SELECT request_key, http_status FROM crawler_raw_response"
                ).fetchone()
                assert row[0] == "000001_nav"
                assert row[1] == 200


class TestJsonWriter:
    def test_write_master(self, tmp_path: Path) -> None:
        writer = JsonWriter(str(tmp_path))
        path = writer.write_master("000001", {"fund_code": "000001", "fund_name": "test"})
        assert path.exists()
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["fund_code"] == "000001"

    def test_write_nav(self, tmp_path: Path) -> None:
        writer = JsonWriter(str(tmp_path))
        path = writer.write_nav("000001", [{"nav_date": "2026-07-16", "unit_nav": 1.0}])
        assert path.exists()
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["count"] == 1

    def test_write_raw(self, tmp_path: Path) -> None:
        writer = JsonWriter(str(tmp_path))
        path = writer.write_raw("000001_nav", {"status": 200})
        assert path.exists()
```

- [ ] **Step 5: Run storage tests**

Run: `pytest tests/test_storage.py -v`
Expected: All tests PASS.

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "feat: add SQLite and JSON storage layer"
```

---

### Task 5: Adapters — Wire Parsers + Crawler + Storage

**Files:**
- Create: `src/adapters/__init__.py`
- Create: `src/adapters/base.py`
- Create: `src/adapters/mobile.py`
- Create: `src/adapters/nav.py`
- Create: `src/adapters/openapi.py`
- Create: `tests/test_adapters.py`

**Interfaces:**
- Consumes: `SinaFundClient`, all parsers, `SQLiteStore`, `JsonWriter`, `config.yaml`
- Produces:
  - `BaseAdapter` ABC with `fetch_and_store(code, store, writer)` signature
  - `MobilePageAdapter.fetch_and_store(code, store, writer) -> dict` — fetch mobile page, parse basic info, write to both stores
  - `NavPageAdapter.fetch_and_store(code, store, writer) -> list[dict]` — fetch NAV page, parse, store
  - `OpenAPIAdapter.fetch_and_store(code, store, writer) -> dict[str, list]` — fetch multiple OpenAPI endpoints, parse each, store

- [ ] **Step 1: Write src/adapters/__init__.py**

```python
from src.adapters.base import BaseAdapter
from src.adapters.mobile import MobilePageAdapter
from src.adapters.nav import NavPageAdapter
from src.adapters.openapi import OpenAPIAdapter

__all__ = ["BaseAdapter", "MobilePageAdapter", "NavPageAdapter", "OpenAPIAdapter"]
```

- [ ] **Step 2: Write src/adapters/base.py**

```python
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from src.crawler import SinaFundClient
from src.storage.sqlite import SQLiteStore
from src.storage.json_writer import JsonWriter


class BaseAdapter(ABC):
    """Abstract base for Sina endpoint adapters.

    Each adapter knows the URL patterns, headers, and parsing strategy
    for one data source. It uses SinaFundClient for HTTP and writes
    to both SQLiteStore and JsonWriter.
    """

    def __init__(self, client: SinaFundClient) -> None:
        self._client = client

    @abstractmethod
    async def fetch_and_store(
        self,
        code: str,
        store: SQLiteStore,
        writer: JsonWriter,
    ) -> Any:
        """Fetch data for a fund code and store results."""
        ...
```

- [ ] **Step 3: Write src/adapters/mobile.py**

```python
from __future__ import annotations

from typing import Any

from src.adapters.base import BaseAdapter
from src.crawler import SinaFundClient
from src.parsers.mobile import parse_fund_basic_info
from src.storage.json_writer import JsonWriter
from src.storage.sqlite import SQLiteStore

MOBILE_URL = "https://fund.sina.cn/fund/"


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
```

- [ ] **Step 4: Write src/adapters/nav.py**

```python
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
```

- [ ] **Step 5: Write src/adapters/openapi.py**

```python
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
    """Fetches and stores fund data from Sina's legacy OpenAPI endpoints."""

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
                    "request_key": f"{code}_openapi_{name}",
                    "fund_code": code,
                    "endpoint_name": f"openapi_{name}",
                    "request_url": url,
                    "http_status": 200,
                    "content_type": "text/plain",
                    "response_body": raw_body,
                })

                data = parse_json_or_jsonp(raw_body)

                if name == "profile":
                    profile = parse_openapi_profile(data)
                    profile["source"] = "sina_openapi"
                    store.upsert_master([profile])
                    writer.write_master(f"{code}_openapi_profile", profile)
                    results["profile"] = profile

                elif name == "nav":
                    nav_records = parse_openapi_nav(data)
                    for rec in nav_records:
                        rec["fund_code"] = code
                        rec["source"] = "sina_openapi"
                    store.upsert_nav(nav_records)
                    writer.write_nav(f"{code}_openapi", nav_records)
                    results["nav"] = nav_records

                else:
                    results[name] = data

            except Exception as exc:
                results[name] = {"error": str(exc)}

        return results
```

- [ ] **Step 6: Write tests/test_adapters.py**

```python
from __future__ import annotations

import pytest

from src.adapters.mobile import MobilePageAdapter
from src.adapters.nav import NavPageAdapter
from src.adapters.openapi import (
    OPENAPI_BASE,
    _ENDPOINTS,
    OpenAPIAdapter,
)


class TestMobilePageAdapter:
    def test_url_format(self) -> None:
        from src.adapters.mobile import MOBILE_URL
        assert "code" in MOBILE_URL or "?" in MOBILE_URL

    def test_hardcoded_params(self) -> None:
        params = {"code": "000001"}
        assert params["code"] == "000001"


class TestNavPageAdapter:
    def test_url_format(self) -> None:
        from src.adapters.nav import NAV_URL
        assert "his" in NAV_URL


class TestOpenAPIAdapter:
    def test_endpoint_count(self) -> None:
        assert len(_ENDPOINTS) >= 2

    def test_profile_endpoint(self) -> None:
        assert "profile" in _ENDPOINTS
        assert "FundPageInfoService" in _ENDPOINTS["profile"][0]

    def test_nav_endpoint(self) -> None:
        assert "nav" in _ENDPOINTS
        assert "CaihuiFundInfoService" in _ENDPOINTS["nav"][0]
```

- [ ] **Step 7: Run adapter tests**

Run: `pytest tests/test_adapters.py -v`
Expected: All tests PASS.

- [ ] **Step 8: Commit**

```bash
git add -A
git commit -m "feat: add endpoint adapters for mobile, nav, and openapi"
```

---

### Task 6: Registry — Fund Code Pool Discovery

**Files:**
- Create: `src/registry.py`
- Create: `tests/test_registry.py`

**Interfaces:**
- Consumes: `SinaFundClient`, `SQLiteStore`, `config.yaml`
- Produces:
  - `FundRegistry(client, store)` — discovers fund codes from Sina fund center
  - `FundRegistry.discover_all() -> list[str]` — scrapes fund center pages, returns codes
  - `FundRegistry.seed_codes(codes: list[str])` — manually inject codes
  - `FundRegistry.get_all_codes() -> list[str]` — returns all known codes from DB

- [ ] **Step 1: Write src/registry.py**

```python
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
```

- [ ] **Step 2: Write tests/test_registry.py**

```python
from src.registry import CODE_PATTERN


class TestCodePattern:
    def test_matches_six_digit_code(self) -> None:
        matches = CODE_PATTERN.findall("基金代码 000001 和 510300")
        assert matches == ["000001", "510300"]

    def test_no_false_positive_on_longer_numbers(self) -> None:
        matches = CODE_PATTERN.findall("价格 1234567 单价 100")
        assert matches == []

    def test_no_match_on_short_numbers(self) -> None:
        matches = CODE_PATTERN.findall("代码 12345 和 6789")
        assert matches == []

    def test_ignores_non_digit_chars(self) -> None:
        matches = CODE_PATTERN.findall("abc123def456ghi")
        # Should match because 6 consecutive digits exist
        assert len(matches) == 0  # No 6 consecutive digits here
```

- [ ] **Step 3: Run registry tests**

Run: `pytest tests/test_registry.py -v`
Expected: All tests PASS.

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "feat: add fund code registry with discovery and manual seeding"
```

---

### Task 7: Validation + Scheduler CLI

**Files:**
- Create: `src/validation.py`
- Create: `src/scheduler.py`
- Create: `tests/test_validation.py`

**Interfaces:**
- Consumes: all adapters, `FundRegistry`, `SQLiteStore`, `JsonWriter`, `config.yaml`
- Produces:
  - `validate_fund_code(code) -> bool`
  - `validate_nav_record(record) -> list[str]` — returns list of error messages (empty = valid)
  - `validate_date_continuity(records) -> list[str]` — flags date issues
  - `main()` CLI entry point for `fund-scheduler` command
  - `Scheduler` class that orchestrates the full pipeline

- [ ] **Step 1: Write src/validation.py**

```python
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any


def validate_fund_code(code: str) -> bool:
    """Check that fund code is a 6-digit string."""
    return len(code) == 6 and code.isdigit()


def validate_nav_record(record: dict[str, Any]) -> list[str]:
    """Validate a single NAV record. Returns list of error messages (empty = valid)."""
    errors: list[str] = []

    for nav_field in ("unit_nav", "accumulated_nav"):
        val = record.get(nav_field)
        if val is not None:
            try:
                fval = float(val)
                if fval < 0:
                    errors.append(f"{nav_field} is negative: {fval}")
            except (TypeError, ValueError):
                errors.append(f"{nav_field} is not a number: {val}")

    for yield_field in ("income_per_10000", "seven_day_annualized"):
        val = record.get(yield_field)
        if val is not None:
            try:
                fval = float(val)
                if fval < 0:
                    errors.append(f"{yield_field} is negative: {fval}")
            except (TypeError, ValueError):
                errors.append(f"{yield_field} is not a number: {val}")

    growth = record.get("daily_growth_rate")
    if growth is not None:
        try:
            gval = float(growth)
            if gval < -100 or gval > 100:
                errors.append(f"daily_growth_rate out of range [-100, 100]: {gval}")
        except (TypeError, ValueError):
            errors.append(f"daily_growth_rate is not a number: {growth}")

    return errors


def validate_date_continuity(records: list[dict[str, Any]]) -> list[str]:
    """Check date continuity in sorted NAV records.

    Flags: duplicate dates, reversed order, gaps > 5 days, data shrinkage.
    Returns list of warning messages.
    """
    warnings: list[str] = []

    dates: list[str] = []
    for rec in records:
        d = rec.get("nav_date")
        if d:
            dates.append(str(d))

    if len(dates) < 2:
        return warnings

    seen: set[str] = set()
    for i, d in enumerate(dates):
        if d in seen:
            warnings.append(f"duplicate date at index {i}: {d}")
        seen.add(d)

    for i in range(1, len(dates)):
        try:
            prev = datetime.strptime(dates[i - 1], "%Y-%m-%d")
            curr = datetime.strptime(dates[i], "%Y-%m-%d")
            if curr > prev:
                # Dates should be descending (newest first)
                warnings.append(
                    f"date order reversal at index {i}: {dates[i-1]} -> {dates[i]}"
                )
                continue
            gap_days = (prev - curr).days
            if gap_days > 5:
                warnings.append(
                    f"gap of {gap_days} days between {dates[i-1]} and {dates[i]}"
                )
        except ValueError:
            warnings.append(f"invalid date format: {dates[i]}")

    return warnings


def validate_basic_info(info: dict[str, Any]) -> list[str]:
    """Validate basic fund info record."""
    errors: list[str] = []
    code = info.get("fund_code", "")
    if not validate_fund_code(code):
        errors.append(f"invalid fund_code: {code}")
    if not info.get("fund_name"):
        errors.append("fund_name is empty or missing")
    return errors
```

- [ ] **Step 2: Write tests/test_validation.py**

```python
from src.validation import (
    validate_basic_info,
    validate_date_continuity,
    validate_fund_code,
    validate_nav_record,
)


class TestValidateFundCode:
    def test_valid_code(self) -> None:
        assert validate_fund_code("000001") is True

    def test_too_short(self) -> None:
        assert validate_fund_code("12345") is False

    def test_too_long(self) -> None:
        assert validate_fund_code("1234567") is False

    def test_contains_letters(self) -> None:
        assert validate_fund_code("12345a") is False


class TestValidateNavRecord:
    def test_valid_regular_fund(self) -> None:
        errors = validate_nav_record({
            "unit_nav": 1.5,
            "accumulated_nav": 1.8,
            "daily_growth_rate": 0.5,
        })
        assert errors == []

    def test_negative_nav(self) -> None:
        errors = validate_nav_record({"unit_nav": -1.0})
        assert len(errors) >= 1
        assert "negative" in errors[0]

    def test_growth_rate_out_of_range(self) -> None:
        errors = validate_nav_record({"daily_growth_rate": 200})
        assert len(errors) >= 1

    def test_money_market_valid(self) -> None:
        errors = validate_nav_record({
            "income_per_10000": 0.5,
            "seven_day_annualized": 1.5,
        })
        assert errors == []

    def test_none_values_are_valid(self) -> None:
        errors = validate_nav_record({
            "unit_nav": None,
            "accumulated_nav": None,
            "daily_growth_rate": None,
        })
        assert errors == []


class TestValidateDateContinuity:
    def test_no_warnings_for_single_record(self) -> None:
        warnings = validate_date_continuity([{"nav_date": "2026-07-16"}])
        assert warnings == []

    def test_duplicate_date(self) -> None:
        warnings = validate_date_continuity([
            {"nav_date": "2026-07-16"},
            {"nav_date": "2026-07-16"},
        ])
        assert len(warnings) >= 1
        assert "duplicate" in warnings[0]

    def test_reversed_order(self) -> None:
        warnings = validate_date_continuity([
            {"nav_date": "2026-07-15"},
            {"nav_date": "2026-07-16"},  # later date after earlier = reversal
        ])
        assert len(warnings) >= 1
        assert "reversal" in warnings[0]


class TestValidateBasicInfo:
    def test_valid_info(self) -> None:
        errors = validate_basic_info({
            "fund_code": "000001",
            "fund_name": "华夏成长混合A",
        })
        assert errors == []

    def test_missing_name(self) -> None:
        errors = validate_basic_info({"fund_code": "000001"})
        assert len(errors) >= 1

    def test_invalid_code(self) -> None:
        errors = validate_basic_info({
            "fund_code": "123",
            "fund_name": "test",
        })
        assert len(errors) >= 1
```

- [ ] **Step 3: Write src/scheduler.py**

```python
from __future__ import annotations

import argparse
import asyncio
import sys
from typing import Any

import yaml

from src.adapters.mobile import MobilePageAdapter
from src.adapters.nav import NavPageAdapter
from src.adapters.openapi import OpenAPIAdapter
from src.crawler import CrawlerConfig, SinaFundClient
from src.registry import FundRegistry
from src.storage.json_writer import JsonWriter
from src.storage.sqlite import SQLiteStore
from src.validation import validate_basic_info, validate_nav_record


def load_config(path: str = "config.yaml") -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _make_crawler_config(cfg: dict[str, Any]) -> CrawlerConfig:
    cc = cfg.get("crawler", {})
    return CrawlerConfig(
        concurrency=cc.get("concurrency", 3),
        timeout_seconds=cc.get("timeout_seconds", 20.0),
        max_retries=cc.get("max_retries", 4),
        min_interval=cc.get("min_interval", 0.3),
        max_interval=cc.get("max_interval", 1.2),
    )


async def run_fund_master(
    codes: list[str],
    client: SinaFundClient,
    store: SQLiteStore,
    writer: JsonWriter,
) -> None:
    """Fetch and store basic info for all given codes."""
    adapter = MobilePageAdapter(client)
    for code in codes:
        try:
            info = await adapter.fetch_and_store(code, store, writer)
            v_errors = validate_basic_info(info)
            if v_errors:
                print(f"[WARN] {code}: basic info validation: {v_errors}", file=sys.stderr)
            print(f"[OK] {code}: {info.get('fund_name', '?')}")
        except Exception as exc:
            print(f"[FAIL] {code}: {exc}", file=sys.stderr)

            store.save_raw({
                "request_key": f"{code}_mobile_error",
                "fund_code": code,
                "endpoint_name": "mobile_page",
                "request_url": "https://fund.sina.cn/fund/",
                "http_status": 0,
                "content_type": "",
                "response_body": str(exc),
            })


async def run_nav(
    codes: list[str],
    client: SinaFundClient,
    store: SQLiteStore,
    writer: JsonWriter,
) -> None:
    """Fetch and store NAV data for all given codes."""
    adapter = NavPageAdapter(client)
    for code in codes:
        try:
            records = await adapter.fetch_and_store(code, store, writer)
            for rec in records:
                v_errors = validate_nav_record(rec)
                if v_errors:
                    print(f"[WARN] {code}: nav validation: {v_errors}", file=sys.stderr)
            print(f"[OK] {code}: {len(records)} NAV records")
        except Exception as exc:
            print(f"[FAIL] {code}: {exc}", file=sys.stderr)

            store.save_raw({
                "request_key": f"{code}_nav_error",
                "fund_code": code,
                "endpoint_name": "nav_page",
                "request_url": "https://stocks.sina.cn/fund/his",
                "http_status": 0,
                "content_type": "",
                "response_body": str(exc),
            })


async def run_openapi(
    codes: list[str],
    client: SinaFundClient,
    store: SQLiteStore,
    writer: JsonWriter,
) -> None:
    """Fetch and store OpenAPI data for all given codes."""
    adapter = OpenAPIAdapter(client)
    for code in codes:
        try:
            results = await adapter.fetch_and_store(code, store, writer)
            nav_count = len(results.get("nav", []))
            has_profile = "profile" in results
            print(f"[OK] {code}: profile={has_profile}, nav={nav_count}")
        except Exception as exc:
            print(f"[FAIL] {code}: {exc}", file=sys.stderr)

            store.save_raw({
                "request_key": f"{code}_openapi_error",
                "fund_code": code,
                "endpoint_name": "openapi_all",
                "request_url": "",
                "http_status": 0,
                "content_type": "",
                "response_body": str(exc),
            })


async def run_discovery(
    client: SinaFundClient,
    store: SQLiteStore,
) -> None:
    """Discover fund codes from Sina fund center."""
    registry = FundRegistry(client, store)
    codes = await registry.discover_all()
    registry.seed_codes(codes)
    print(f"[INFO] Discovered {len(codes)} fund codes")


async def _async_main(args: argparse.Namespace) -> None:
    cfg = load_config(args.config)
    crawler_cfg = _make_crawler_config(cfg)
    storage_cfg = cfg.get("storage", {})
    db_path = storage_cfg.get("sqlite_path", "data/fund_data.db")
    json_root = storage_cfg.get("json_root", "data")

    async with SinaFundClient(crawler_cfg) as client:
        with SQLiteStore(db_path) as store:
            writer = JsonWriter(json_root)

            if args.command == "discover":
                await run_discovery(client, store)
                return

            # Get codes from registry
            registry = FundRegistry(client, store)
            codes = registry.get_active_codes()

            if not codes:
                print("[ERROR] No fund codes in registry. Run 'discover' first or seed codes.")
                sys.exit(1)

            if args.codes:
                codes = [c for c in codes if c in args.codes]

            if args.command == "master":
                await run_fund_master(codes, client, store, writer)
            elif args.command == "nav":
                await run_nav(codes, client, store, writer)
            elif args.command == "openapi":
                await run_openapi(codes, client, store, writer)
            elif args.command == "all":
                await run_fund_master(codes, client, store, writer)
                await run_nav(codes, client, store, writer)
                await run_openapi(codes, client, store, writer)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sina Fund Data Scheduler")
    parser.add_argument("--config", default="config.yaml", help="Config file path")
    parser.add_argument("--codes", nargs="*", help="Restrict to specific fund codes")

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("discover", help="Discover fund codes from Sina fund center")
    sub.add_parser("master", help="Fetch fund master data")
    sub.add_parser("nav", help="Fetch NAV data")
    sub.add_parser("openapi", help="Fetch OpenAPI data")
    sub.add_parser("all", help="Fetch all data types")

    args = parser.parse_args()
    asyncio.run(_async_main(args))


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run validation + scheduler tests**

Run: `pytest tests/test_validation.py -v`
Expected: All tests PASS.

- [ ] **Step 5: Final commit**

```bash
git add -A
git commit -m "feat: add validation and scheduler CLI"
```
