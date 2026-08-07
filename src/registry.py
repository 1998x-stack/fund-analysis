from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from src.crawler import SinaFundClient
from src.storage.sqlite import SQLiteStore

FUND_CENTER_URL = "https://money.finance.sina.com.cn/fund_center/"

# ── 天天基金 (eastmoney) fund_type → 统一分类映射 ──────────────────────

EM_TYPE_TO_CATEGORY: dict[str, str] = {
    "股票型": "equity",
    "混合型": "mixed",
    "债券型": "bond",
    "货币型": "money_market",
    "指数型": "index",
    "QDII": "qdii",
    "FOF": "fof",
    "REITs": "reits",
    "ETF-场内": "etf",
    "ETF-联接": "etf_link",
    "LOF": "lof",
    "封闭式": "closed",
    "分级杠杆": "structured",
    "理财基金": "wealth",
}

# Known code prefix → sub_category hints
CATEGORY_BY_PREFIX: dict[str, str] = {
    "51": "etf_sh",
    "52": "etf_sh",
    "56": "etf_sh",
    "58": "etf_sh",
    "159": "etf_sz",
    "16": "lof",
}


def fund_type_to_category(fund_type: str | None) -> str | None:
    """Map eastmoney fund_type string to canonical category."""
    if not fund_type:
        return None
    for key, cat in EM_TYPE_TO_CATEGORY.items():
        if key in fund_type:
            return cat
    return None


# ── 天天基金全量列表抓取 ──────────────────────────────────────────

EASTMONEY_URL = "https://fund.eastmoney.com/js/fundcode_search.js"


async def fetch_eastmoney_list(
    client: SinaFundClient | None = None,
    cache_path: str | None = "data/fund_registry/eastmoney_all.json",
) -> list[dict[str, Any]]:
    """Fetch the eastmoney fundcode_search.js and parse into structured records.

    Returns list of dicts: {fund_code, fund_name, fund_type, category, discover_source}
    If network is blocked, falls back to cached file if available.
    """
    if client is None:
        import httpx
        async with httpx.AsyncClient(headers={
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
            ),
        }) as hc:
            text = await _do_fetch(hc)
    else:
        text = await _do_fetch_via_client(client)

    if text is None and cache_path:
        text = _read_cache(cache_path)

    if text is None:
        return []

    records = _parse_eastmoney_js(text)

    # Cache to disk
    if cache_path and records:
        Path(cache_path).parent.mkdir(parents=True, exist_ok=True)
        Path(cache_path).write_text(
            json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    return records


async def _do_fetch(hc: Any) -> str | None:
    """Try to fetch eastmoney JS file with plain httpx."""
    try:
        resp = await hc.get(EASTMONEY_URL, timeout=15)
        if resp.status_code == 200:
            return resp.text
    except Exception:
        pass
    return None


async def _do_fetch_via_client(client: SinaFundClient) -> str | None:
    """Try to fetch via SinaFundClient (with retry/backoff)."""
    try:
        return await client.get_text(EASTMONEY_URL)
    except Exception:
        return None


def _read_cache(cache_path: str) -> str | None:
    path = Path(cache_path)
    if path.exists():
        return json.dumps(json.loads(path.read_text(encoding="utf-8")))
    return None


def _parse_eastmoney_js(js_text: str) -> list[dict[str, Any]]:
    """Parse eastmoney JS format into structured records.

    Input: var r = [["000001","HXCZ","华夏成长混合","混合型","hxczhh"], ...]
    Output: [{fund_code, fund_name, fund_type, category, discover_source}, ...]
    """
    # Extract the JSON array from `var r = [...]` or similar
    m = re.search(r"=\s*(\[.*?\])\s*;?\s*$", js_text.strip(), re.DOTALL)
    if not m:
        raise ValueError("Cannot parse eastmoney JS: no array found")

    raw_list = json.loads(m.group(1))
    records: list[dict[str, Any]] = []
    seen_codes: set[str] = set()

    for item in raw_list:
        if not isinstance(item, list) or len(item) < 4:
            continue
        code = str(item[0]).strip()
        name = str(item[2]).strip()
        fund_type = str(item[3]).strip()

        if not code.isdigit() or len(code) != 6:
            continue
        if code in seen_codes:
            continue
        seen_codes.add(code)

        category = fund_type_to_category(fund_type)
        nav_type = "money_market" if fund_type == "货币型" else "bond" if fund_type == "债券型" else "unit"

        records.append({
            "fund_code": code,
            "fund_name": name,
            "fund_type": fund_type,
            "category": category,
            "nav_type": nav_type,
            "discover_source": "eastmoney",
        })

    return records


# ── hq.sinajs.cn 批量验证 ──────────────────────────────────────────

SINAJS_URL = "https://hq.sinajs.cn/list="
# Captures fund_code and fund_name (first field before comma)
SINAJS_PATTERN = re.compile(r'var hq_str_f_(\d+)="([^,"]*)')


async def verify_codes_via_sinajs(
    codes: list[str],
    batch_size: int = 50,
) -> dict[str, str | None]:
    """Batch-validate fund codes via hq.sinajs.cn.

    Returns {code: fund_name or None if invalid}.
    fund_name is extracted (first field before comma).
    """
    import httpx

    results: dict[str, str | None] = {}
    async with httpx.AsyncClient(headers={
        "Referer": "https://finance.sina.com.cn",
    }) as client:
        for i in range(0, len(codes), batch_size):
            batch = codes[i:i + batch_size]
            list_str = ",".join(f"f_{c}" for c in batch)
            try:
                resp = await client.get(f"{SINAJS_URL}{list_str}", timeout=10)
                text = resp.content.decode("gbk")
                for m in SINAJS_PATTERN.finditer(text):
                    code, raw = m.group(1), m.group(2)
                    if raw:
                        name = raw.split(",")[0] if raw else ""
                        results[code] = name if name else None
                    else:
                        results[code] = None
            except Exception:
                for code in batch:
                    results[code] = None

    return results


async def discover_from_sinajs(
    candidate_codes: list[str],
    store: SQLiteStore,
    batch_size: int = 50,
) -> list[str]:
    """Probe candidate codes via sinajs and add valid ones to the registry.

    Returns list of newly discovered valid codes.
    """
    verified = await verify_codes_via_sinajs(candidate_codes, batch_size)
    valid: list[str] = []
    invalid: list[str] = []
    for code, name in verified.items():
        if name is not None:
            valid.append(code)
        else:
            invalid.append(code)

    # Insert valid ones
    records = [
        {"fund_code": c, "fund_name": verified[c], "discover_source": "sinajs"}
        for c in valid
    ]
    if records:
        store.seed_batch(records)
        store.mark_invalid(invalid)

    return valid


# ── sinajs 批量净值抓取 ──────────────────────────────────────────

SINAJS_NAV_PATTERN = re.compile(r'var hq_str_f_(\d+)="([^"]*)"')


def _parse_sinajs_response(raw: str) -> list[dict[str, Any]]:
    """Parse hq.sinajs.cn response into NAV records.

    Input: var hq_str_f_000001="华夏成长混合A,1.403,3.976,1.46,2026-07-16,25.9234";
    Output: [{fund_code, nav_date, unit_nav, accumulated_nav, source}, ...]
    """
    records: list[dict[str, Any]] = []
    for line in raw.strip().split("\n"):
        m = SINAJS_NAV_PATTERN.match(line.strip())
        if not m:
            continue
        code, csv = m.group(1), m.group(2)
        if not csv:
            continue
        parts = csv.split(",")
        if len(parts) < 6:
            continue
        name = parts[0]
        field2 = _parse_float(parts[1])
        field3 = _parse_float(parts[2])
        nav_date = parts[4].strip() if parts[4].strip() else None
        if not nav_date:
            continue

        is_money = "货币" in name or (
            field2 is not None and field2 < 1.0
            and field3 is not None and field3 < 5.0
        )
        if is_money:
            records.append({
                "fund_code": code,
                "nav_date": nav_date,
                "income_per_10k": field2,
                "annualized_7d": field3,
                "source": "sinajs_bulk",
            })
        else:
            records.append({
                "fund_code": code,
                "nav_date": nav_date,
                "unit_nav": field2,
                "accumulated_nav": field3,
                "source": "sinajs_bulk",
            })
    return records


def _parse_float(val: str | None) -> float | None:
    if not val:
        return None
    try:
        return float(val.strip())
    except (ValueError, AttributeError):
        return None


async def fetch_sinajs_nav_bulk(
    codes: list[str],
    store: SQLiteStore,
    writer: Any | None = None,
    batch_size: int = 50,
) -> int:
    """Bulk-fetch NAV data from hq.sinajs.cn for all given codes.

    Saves raw responses, parses into NAV records, stores to fund_nav.
    Returns number of NAV records stored.
    """
    import httpx
    total = 0
    async with httpx.AsyncClient(headers={
        "Referer": "https://finance.sina.com.cn",
    }) as client:
        for i in range(0, len(codes), batch_size):
            batch = codes[i:i + batch_size]
            list_str = ",".join(f"f_{c}" for c in batch)
            page = i // batch_size + 1
            try:
                resp = await client.get(f"{SINAJS_URL}{list_str}", timeout=15)
                raw = resp.content.decode("gbk")

                store.save_raw({
                    "fund_code": "_batch_",
                    "endpoint": "sinajs_bulk",
                    "source": "sinajs",
                    "url": f"{SINAJS_URL}...",
                    "http_status": resp.status_code,
                    "page": page,
                    "response_body": raw,
                })

                records = _parse_sinajs_response(raw)
                if records:
                    store.upsert_nav(records)
                    total += len(records)
                    if writer:
                        writer.write_raw(f"sinajs_bulk_p{page}", {
                            "codes": batch, "nav_count": len(records),
                        })
                print(f"  [BATCH {page}] {len(batch)} codes → {len(records)} NAV records")
            except Exception as e:
                print(f"  [BATCH {page}] FAIL: {e}")
    return total


# ── FundRegistry (保留原接口，增强) ──────────────────────────────

class FundRegistry:
    """Manages the fund code pool with multi-source discovery."""

    def __init__(self, client: SinaFundClient, store: SQLiteStore) -> None:
        self._client = client
        self._store = store

    async def discover_all(self) -> list[str]:
        """Discover fund codes from Sina fund center (legacy, may return garbage)."""
        codes: set[str] = set()
        CODE_PATTERN = re.compile(r"\b(\d{6})\b")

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

        return sorted(codes)

    async def bootstrap_from_eastmoney(self) -> int:
        """Fetch eastmoney fund list and seed into DB.

        Returns number of new codes inserted.
        """
        records = await fetch_eastmoney_list(self._client)
        if not records:
            return 0

        known = set(self.get_active_codes())
        new_records = [r for r in records if r["fund_code"] not in known]
        if not new_records:
            return 0

        return self._store.seed_batch(new_records)

    def get_active_codes(self) -> list[str]:
        return self._store.get_active_codes()

    def get_codes_by_category(self, category: str) -> list[str]:
        return self._store.get_codes_by_category(category)

    def get_stats(self) -> dict[str, int]:
        return self._store.get_registry_stats()

    def seed_codes(self, codes: list[str]) -> int:
        return self._store.seed_codes(codes)
