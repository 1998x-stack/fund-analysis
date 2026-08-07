from __future__ import annotations

import argparse
import asyncio
import random
import sys
from typing import Any

import yaml

from src.adapters.mobile import MobilePageAdapter
from src.adapters.nav import NavPageAdapter
from src.adapters.openapi import OpenAPIAdapter
from src.crawler import CrawlerConfig, SinaFundClient
from src.storage.json_writer import JsonWriter
from src.storage.sqlite import SQLiteStore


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
    """Fetch master data for all given codes (original behavior)."""
    adapter = MobilePageAdapter(client)
    for code in codes:
        try:
            info = await adapter.fetch_and_store(code, store, writer)
            print(f"[OK] {code}: {info.get('fund_name', '?')}")
        except Exception as exc:
            print(f"[FAIL] {code}: {exc}", file=sys.stderr)


async def run_nav(
    codes: list[str],
    client: SinaFundClient,
    store: SQLiteStore,
    writer: JsonWriter,
) -> None:
    """Fetch NAV for all given codes (original behavior)."""
    for code in codes:
        try:
            basic = store.get_basic(code)
            fund_type = basic.get("fund_type") if basic else None
            adapter = NavPageAdapter(client, fund_type=fund_type)
            records = await adapter.fetch_and_store(code, store, writer)
            print(f"[OK] {code}: {len(records)} NAV records")
        except Exception as exc:
            print(f"[FAIL] {code}: {exc}", file=sys.stderr)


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


# ── 新增 phased commands ────────────────────────────────────────

async def run_fetch_sinajs(
    store: SQLiteStore,
    writer: JsonWriter,
) -> None:
    """Bulk-fetch NAV from hq.sinajs.cn for all active codes."""
    from src.registry import fetch_sinajs_nav_bulk
    codes = store.get_active_codes()
    if not codes:
        print("[WARN] No active codes in registry")
        return
    print(f"[INFO] Sinajs bulk: {len(codes)} codes...")
    count = await fetch_sinajs_nav_bulk(codes, store, writer)
    print(f"[OK] Sinajs bulk: {count} NAV records stored")


async def run_fetch_master(
    client: SinaFundClient,
    store: SQLiteStore,
    writer: JsonWriter,
) -> None:
    """Fetch master data only for codes missing fund_type."""
    codes = store.get_codes_missing_fund_type()
    if not codes:
        print("[OK] All codes already have fund_type")
        return
    adapter = MobilePageAdapter(client)
    total = len(codes)
    print(f"[INFO] Master fetch: {total} codes need fund_type...")
    for i, code in enumerate(codes, 1):
        try:
            info = await adapter.fetch_and_store(code, store, writer)
            ft = info.get("fund_type", "?")
            print(f"  [{i}/{total}] {code}: {info.get('fund_name','?')} | type={ft}")
        except Exception as exc:
            print(f"  [{i}/{total}] {code}: FAIL - {exc}")
        if i < total:
            await asyncio.sleep(random.uniform(*_PER_CODE_DELAY))


async def run_fetch_nav(
    client: SinaFundClient,
    store: SQLiteStore,
    writer: JsonWriter,
) -> None:
    """Fetch NAV page only for codes missing NAV from sina_nav."""
    codes = store.get_codes_missing_nav()
    if not codes:
        print("[OK] All codes already have NAV data")
        return
    total = len(codes)
    print(f"[INFO] NAV fetch: {total} codes need NAV...")
    for i, code in enumerate(codes, 1):
        try:
            basic = store.get_basic(code)
            fund_type = basic.get("fund_type") if basic else None
            adapter = NavPageAdapter(client, fund_type=fund_type)
            records = await adapter.fetch_and_store(code, store, writer)
            print(f"  [{i}/{total}] {code}: {len(records)} NAV records")
        except Exception as exc:
            print(f"  [{i}/{total}] {code}: FAIL - {exc}")
        if i < total:
            await asyncio.sleep(random.uniform(*_PER_CODE_DELAY))


async def run_fetch_all(
    store: SQLiteStore,
    writer: JsonWriter,
) -> None:
    """Phase 1: sinajs bulk. Phase 2: master+nav parallel per-code."""
    # Phase 1: sinajs bulk (fast, cheap)
    await run_fetch_sinajs(store, writer)

    # Phase 2: master + nav in parallel for each code using separate clients
    master_codes = set(store.get_codes_missing_fund_type())
    nav_codes = set(store.get_codes_missing_nav())
    if not master_codes and not nav_codes:
        print("[OK] All codes already have fund_type and NAV data")
        return

    all_codes = sorted(master_codes | nav_codes)
    print(f"[INFO] Processing {len(all_codes)} codes: "
          f"{len(master_codes)} need master, {len(nav_codes)} need NAV")

    from src.crawler import CrawlerConfig
    cfg = CrawlerConfig(concurrency=3, timeout_seconds=20, max_retries=4,
                        min_interval=0.3, max_interval=1.2)

    async with SinaFundClient(cfg) as master_client, \
               SinaFundClient(cfg) as nav_client:
        adapter_master = MobilePageAdapter(master_client)
        total = len(all_codes)
        for i, code in enumerate(all_codes, 1):
            tasks = []
            labels = []

            if code in master_codes:
                tasks.append(adapter_master.fetch_and_store(code, store, writer))
                labels.append("master")
            if code in nav_codes:
                basic = store.get_basic(code)
                ft = basic.get("fund_type") if basic else None
                adapter_nav = NavPageAdapter(nav_client, fund_type=ft)
                tasks.append(adapter_nav.fetch_and_store(code, store, writer))
                labels.append("nav")

            if tasks:
                results = await asyncio.gather(*tasks, return_exceptions=True)
                parts = []
                for j, r in enumerate(results):
                    if isinstance(r, Exception):
                        parts.append(f"{labels[j]}=FAIL")
                    elif labels[j] == "master":
                        parts.append("master=ok")
                    else:
                        parts.append(f"nav={len(r)}rec")
                print(f"  [{i}/{total}] {code}: {' '.join(parts)}")

            if i < total:
                await asyncio.sleep(random.uniform(*_PER_CODE_DELAY))


async def run_discovery(
    client: SinaFundClient,
    store: SQLiteStore,
) -> None:
    """Discover fund codes from Sina fund center (legacy, may return garbage)."""
    from src.registry import FundRegistry
    registry = FundRegistry(client, store)
    codes = await registry.discover_all()
    if codes:
        inserted = store.seed_codes(codes)
        print(f"[INFO] Sina fund center: found {len(codes)} codes, inserted {inserted}")
    else:
        print("[INFO] Sina fund center: no codes found (pages are JS-rendered)")


async def run_bootstrap(
    client: SinaFundClient,
    store: SQLiteStore,
) -> None:
    """Bootstrap fund code pool from eastmoney (primary) + sinajs (fallback)."""
    from src.registry import fetch_eastmoney_list, discover_from_sinajs

    # Phase 1: Try eastmoney
    records = await fetch_eastmoney_list(client)
    if records:
        known = set(store.get_active_codes())
        new_records = [r for r in records if r["fund_code"] not in known]
        inserted = store.seed_batch(new_records)
        stats = store.get_registry_stats()
        print(f"[OK] Eastmoney: {len(records)} total codes, {inserted} new, "
              f"{stats['active']} active in DB")
        print(f"    By category: {stats['by_category']}")
        return

    # Phase 2: eastmoney failed — try sinajs fallback with common prefixes
    print("[WARN] Eastmoney unreachable. Falling back to sinajs prefix probe...")
    prefixes = {
        "00": 100, "01": 50, "02": 50, "05": 50, "11": 30,
        "15": 100, "16": 50, "50": 50, "51": 100, "52": 30,
        "56": 30, "58": 30, "159": 100,
    }
    candidates: list[str] = []
    for prefix, count in prefixes.items():
        p_len = len(prefix)
        for suffix in range(0, count):
            code = f"{prefix}{suffix:0{6 - p_len}d}"
            candidates.append(code)

    valid = await discover_from_sinajs(candidates, store)
    print(f"[OK] Sinajs: found {len(valid)} valid codes out of {len(candidates)} probed")



_PER_CODE_DELAY = (1.5, 3.5)  # seconds between processing each fund code
_PER_SOURCE_DELAY = (1.0, 3.0)  # seconds between data sources for the same fund


async def run_fetch_code(
    code: str,
    client: SinaFundClient,
    store: SQLiteStore,
    writer: JsonWriter,
) -> dict[str, Any]:
    """Fetch all data sources for a single fund code, one at a time."""
    result: dict[str, Any] = {"code": code, "master": None, "nav": None, "openapi": None}

    log_id = store.log_start(code, "fetch_all")

    # 1. Master (basic info from mobile page)
    await asyncio.sleep(random.uniform(*_PER_SOURCE_DELAY))
    try:
        adapter = MobilePageAdapter(client)
        info = await adapter.fetch_and_store(code, store, writer)
        result["name"] = info.get("fund_name")
        result["master"] = "ok"
        print(f"  [OK] master: {info.get('fund_name', '?')}")
    except Exception as exc:
        result["master"] = str(exc)
        print(f"  [FAIL] master: {exc}")

    # 2. NAV history (pass fund_type for money market detection)
    await asyncio.sleep(random.uniform(*_PER_SOURCE_DELAY))
    try:
        basic = store.get_basic(code)
        fund_type = basic.get("fund_type") if basic else None
        adapter = NavPageAdapter(client, fund_type=fund_type)
        records = await adapter.fetch_and_store(code, store, writer)
        result["nav"] = f"{len(records)} records"
        print(f"  [OK] nav: {len(records)} records")
    except Exception as exc:
        result["nav"] = str(exc)
        print(f"  [FAIL] nav: {exc}")

    # 3. OpenAPI
    await asyncio.sleep(random.uniform(*_PER_SOURCE_DELAY))
    nav_records = 0
    try:
        adapter = OpenAPIAdapter(client)
        results = await adapter.fetch_and_store(code, store, writer)
        nav_records = len(results.get("nav", []))
        has_profile = "profile" in results
        result["openapi"] = f"profile={has_profile}, nav={nav_records}"
        print(f"  [OK] openapi: profile={has_profile}, nav={nav_records}")
    except Exception as exc:
        result["openapi"] = str(exc)
        print(f"  [FAIL] openapi: {exc}")

    store.log_finish(log_id, "success", nav_records=nav_records)
    return result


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
            if args.command == "bootstrap":
                await run_bootstrap(client, store)
                return
            if args.command == "fetch-sinajs":
                await run_fetch_sinajs(store, writer)
                return
            if args.command == "fetch-master":
                await run_fetch_master(client, store, writer)
                return
            if args.command == "fetch-nav":
                await run_fetch_nav(client, store, writer)
                return
            if args.command == "fetch-all":
                await run_fetch_all(store, writer)
                return

            codes = store.get_active_codes()

            if not codes:
                print("[ERROR] No fund codes in DB. Use --codes to seed or run 'discover' first.")
                sys.exit(1)

            if args.codes:
                codes = [c for c in codes if c in args.codes]

            if args.command in ("master", "all"):
                await run_fund_master(codes, client, store, writer)
            if args.command in ("nav", "all"):
                await run_nav(codes, client, store, writer)
            if args.command in ("openapi", "all"):
                await run_openapi(codes, client, store, writer)
            if args.command == "fetch":
                total = len(codes)
                for i, code in enumerate(codes, 1):
                    print(f"\n[{i}/{total}] Fetching {code}...")
                    result = await run_fetch_code(code, client, store, writer)
                    r = result
                    print(f"[{i}/{total}] {code} ({r.get('name', '?')}) — master={r['master']}, nav={r['nav']}, openapi={r['openapi']}")
                    if i < total:
                        delay = random.uniform(*_PER_CODE_DELAY)
                        print(f"  Waiting {delay:.1f}s before next code...")
                        await asyncio.sleep(delay)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sina Fund Data Scheduler")
    parser.add_argument("--config", default="config.yaml", help="Config file path")
    parser.add_argument("--codes", nargs="*", help="Restrict to specific fund codes")

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("discover", help="Discover fund codes from Sina fund center")
    sub.add_parser("bootstrap", help="Bootstrap code pool from eastmoney (primary) + sinajs (fallback)")
    sub.add_parser("fetch-sinajs", help="Bulk NAV from hq.sinajs.cn (fast, ~30s)")
    sub.add_parser("fetch-master", help="Fetch master data for codes missing fund_type")
    sub.add_parser("fetch-nav", help="Fetch NAV page for codes missing NAV")
    sub.add_parser("fetch-all", help="sinajs + master+nav parallel, optimized order")
    sub.add_parser("master", help="Fetch fund master data")
    sub.add_parser("nav", help="Fetch NAV data")
    sub.add_parser("openapi", help="Fetch OpenAPI data")
    sub.add_parser("all", help="Fetch all data types")
    sub.add_parser("fetch", help="Fetch all data for codes one-by-one with anti-scraping delays")

    args = parser.parse_args()
    asyncio.run(_async_main(args))


if __name__ == "__main__":
    main()
