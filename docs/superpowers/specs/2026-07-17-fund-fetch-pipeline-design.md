# Sina Fund Data Fetching Pipeline — Design Spec

## Scope

Build a Python package that fetches, parses, validates, and stores Chinese mutual fund
data from three Sina finance data sources. Outputs to SQLite and JSON files.

## Data Sources

1. **Mobile page** — `https://fund.sina.cn/fund/?code=XXXXXX` — static HTML for basic info
   (fund name, type, risk level). The doc recommends against relying on this as primary
   source for anything beyond basics.

2. **Historical NAV page** — `https://stocks.sina.cn/fund/his?code=XXXXXX&vt=4` —
   parsed NAV history. Supports both regular funds (unit/accumulated NAV) and
   money-market funds (yield per 10k, 7-day annualized).

3. **Old OpenAPI** — `https://stock.finance.sina.com.cn/fundInfo/api/openapi.php/` —
   structured JSON/JSONP endpoints for fund profile, dividends, financial indicators,
   holdings, P&L, balance sheet, and paginated NAV history. Known to be unstable;
   included but treated as secondary.

## Components

### FundRegistry
- Scrapes Sina fund center to discover fund codes (ETF, LOF, closed-end, open-end).
- Stores code pool in SQLite `fund_master` table.
- Supports both auto-discovery and manual code injection via config.

### CrawlerCore (SinaFundClient)
- HTTPX async client with semaphore-based concurrency (default 3).
- Configurable timeout (default 20s), retries (default 4), jitter (0.3–1.2s).
- Exponential backoff: `min(2^attempt, 30) + uniform(0, 1)`.
- Handles 429, 5xx, network errors, timeouts.
- Domain-level rate limiting; 3 consecutive 403s pause the domain queue.

### Endpoint Adapters

Each adapter knows its URL patterns, required headers, response types, and which
parser to invoke. Adapters do NOT contain parsing logic — only HTTP orchestration.

| Adapter | Base URL | Parse Method | Output Category |
|---|---|---|---|
| MobilePageAdapter | `fund.sina.cn/fund/` | `parse_fund_basic_info` | fund_master |
| NavPageAdapter | `stocks.sina.cn/fund/his` | `parse_nav_page` | nav |
| OpenAPIAdapter | `openapi.php/*` | `parse_openapi_response` | fund_master / nav / holdings |

### Parser Layer

All parsers are pure functions (no I/O, no state), accepting `str` and returning
typed dicts or dataclasses.

- `parse_json_or_jsonp(text) -> dict` — handles JSONP callback wrapping with regex.
- `parse_fund_basic_info(html, expected_code) -> FundBasicInfo` — BeautifulSoup.
- `parse_nav_page(html) -> list[NavRecord]` — BeautifulSoup, dual schema for
  regular vs money-market funds.
- `parse_openapi_response(endpoint, data) -> dict` — typed per endpoint.

### Storage Layer

Dual output, always written together:

**SQLite tables:**
- `fund_master` — code, name, type, risk level, share class, status, source, timestamps
- `fund_nav` — code, date, unit NAV, accumulated NAV, daily growth, money-market fields,
  source, fetched_at. PK: (fund_code, nav_date)
- `fund_holding` — code, report date, asset code/name/type, value, ratio, quantity, rank.
  PK: (fund_code, report_date, asset_code, asset_type)
- `crawler_raw_response` — request key, code, endpoint, URL, HTTP status, content type,
  response body, hash, fetched_at. PK: request_key

**JSON files:**
- `data/fund_master/<code>.json` — basic info records
- `data/nav/<code>.json` — NAV records
- `data/holdings/<code>.json` — holding records
- `data/raw/<request_key>.json` — raw responses

### Validation

Implementation of Section 11 rules:
- Fund code: `len == 6` and `isdigit()`, name non-empty
- NAV: unit/accumulated >= 0, growth rate in [-100, 100], types consistent per fund
- Date continuity: flag gaps >5 trading days, reversals, duplicates, data shrinkage
- Cross-source: sample-based comparison (deferred — no second API source configured yet)

### Scheduler

From Section 9:
- Fund master: daily
- NAV: trading day 20:00 + next-day 08:00 catch-up
- Holdings/allocations: weekly, increase during quarterly report season
- Manager/profile: weekly or monthly

Exposed as a CLI command `fund-scheduler` that reads a config file and runs the
appropriate task based on a `--mode` flag.

## File Layout

```
fund_analysis/
├── pyproject.toml
├── config.yaml
├── src/
│   ├── __init__.py
│   ├── crawler.py              # SinaFundClient, CrawlerConfig
│   ├── registry.py             # FundRegistry
│   ├── parsers/
│   │   ├── __init__.py
│   │   ├── jsonp.py            # parse_json_or_jsonp
│   │   ├── mobile.py           # parse_fund_basic_info
│   │   ├── nav.py              # parse_nav_page
│   │   └── openapi.py          # typed OpenAPI response parsers
│   ├── adapters/
│   │   ├── __init__.py
│   │   ├── base.py             # BaseAdapter ABC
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
│   ├── test_jsonp.py
│   ├── test_mobile.py
│   ├── test_nav.py
│   ├── test_openapi.py
│   └── test_validation.py
```

## Dependencies

- `httpx` — async HTTP
- `beautifulsoup4` — HTML parsing
- `lxml` — BeautifulSoup backend
- No ORM, no pandas, no heavy frameworks

## Non-Goals

- PostgreSQL / Parquet support (future)
- Playwright integration in the batch pipeline (separate discovery script)
- Web UI or dashboard
- Proxy rotation or stealth fingerprinting
- Real-time / intraday data
