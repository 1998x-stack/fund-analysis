# AGENTS.md — fund-analysis

## What this is

Python package that fetches Chinese mutual fund data from Sina Finance via three
sources (mobile page, historical NAV page, legacy OpenAPI). Outputs to SQLite +
JSON. No ORM, no pandas, no Playwright in the batch pipeline.

## Project structure

```
src/            # package root, flat layout
├── crawler.py      SinaFundClient (async httpx, semaphore, retry, backoff)
├── registry.py     FundRegistry (code pool discovery from Sina fund center)
├── scheduler.py    CLI entry point (fund-scheduler command)
├── validation.py   validate_fund_code, _nav_record, _date_continuity, _basic_info
├── parsers/        pure functions, no I/O
├── adapters/       BaseAdapter ABC + 3 implementations (mobile/nav/openapi)
└── storage/        SQLiteStore (context manager, WAL mode) + JsonWriter
tests/          flat, mirrors src structure
docs/           analysis.md (full crawler strategy), superpowers/ (spec + plan)
```

## Key commands

```bash
pip install -e .            # install package (Python >=3.10)
pytest tests/ -q            # 53 tests, no integration deps
python -m pytest -k "test_name" -v   # single test

fund-scheduler discover     # scrape Sina fund center → seed code pool
fund-scheduler master       # fetch basic info for known codes
fund-scheduler nav          # fetch NAV history
fund-scheduler openapi      # fetch OpenAPI data (may fail — legacy endpoints)
fund-scheduler all          # run master + nav + openapi
fund-scheduler --codes 000001 510300 master   # restrict to specific codes
```

## Architecture notes

- **Parsers are pure functions**: `str -> dict`, no I/O. Easy to test.
- **Adapters own HTTP orchestration** but no parsing logic. Each calls the
  client, saves raw response, calls a parser, writes both stores.
- **Storage always dual**: every adapter writes both SQLite (`INSERT OR REPLACE`)
  and JSON. Never one without the other.
- **crawler_raw_response** stores EVERY HTTP response body regardless of parse
  success. Enables re-parsing without re-fetching.
- **SinaFundClient** uses a concurrency semaphore + random jitter + exponential
  backoff. 3 consecutive 403s pause the domain permanently.
- **OpenAPI endpoints** are known-unstable. Adapter catches per-endpoint
  exceptions and records errors alongside successful results.

## Config

`config.yaml` controls crawler rate limits, scheduler intervals, and storage
paths. Defaults match the doc's recommendations (concurrency=3, retries=4,
jitter 0.3-1.2s).

## Test quirks

- Async tests use `pytest-asyncio` with strict mode (requires `@pytest.mark.asyncio`)
- HTTP mocking via `respx` directly (fixture defined in `test_crawler.py` — no
  `pytest-respx` package available on this system)
- All tests are unit-level (no network, no real HTTP). The 53 tests run in ~5s.
