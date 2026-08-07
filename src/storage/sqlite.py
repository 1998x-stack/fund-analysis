from __future__ import annotations

import hashlib
import sqlite3
from typing import Any


_CREATE_TABLES = """
CREATE TABLE IF NOT EXISTS fund_basic (
    fund_code      TEXT PRIMARY KEY,
    fund_name      TEXT NOT NULL,
    fund_type      TEXT,
    risk_level     TEXT,
    mgmt_company   TEXT,
    nav_type       TEXT DEFAULT 'unit',
    category       TEXT,
    sub_category   TEXT,
    discover_source TEXT DEFAULT 'manual',
    is_valid       INTEGER DEFAULT 1,
    status         TEXT DEFAULT 'active',
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS fund_nav (
    fund_code       TEXT NOT NULL,
    nav_date        TEXT NOT NULL,
    nav_type        TEXT NOT NULL DEFAULT 'unit',
    unit_nav        REAL,
    accumulated_nav REAL,
    income_per_10k  REAL,
    annualized_7d   REAL,
    source          TEXT NOT NULL,
    fetched_at      TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (fund_code, nav_date, source)
);

CREATE TABLE IF NOT EXISTS fund_daily_return (
    fund_code   TEXT NOT NULL,
    nav_date    TEXT NOT NULL,
    return_pct  REAL NOT NULL,
    source      TEXT NOT NULL,
    fetched_at  TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (fund_code, nav_date, source)
);

CREATE TABLE IF NOT EXISTS fund_holding (
    fund_code       TEXT NOT NULL,
    report_date     TEXT NOT NULL,
    asset_code      TEXT NOT NULL,
    asset_name      TEXT,
    asset_type      TEXT,
    holding_value   REAL,
    holding_ratio   REAL,
    holding_quantity REAL,
    rank_no         INTEGER,
    source          TEXT,
    fetched_at      TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (fund_code, report_date, asset_code, asset_type)
);

CREATE TABLE IF NOT EXISTS raw_response (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    fund_code    TEXT NOT NULL,
    endpoint     TEXT NOT NULL,
    source       TEXT NOT NULL,
    url          TEXT,
    http_status  INTEGER,
    page         INTEGER DEFAULT 1,
    response_body TEXT,
    response_hash TEXT,
    fetched_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS fetch_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    fund_code   TEXT NOT NULL,
    task        TEXT NOT NULL,
    status      TEXT NOT NULL,
    sources_hit INTEGER DEFAULT 0,
    nav_records INTEGER DEFAULT 0,
    error_msg   TEXT,
    started_at  TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at TEXT
);
"""


_CALC_RETURN = """
INSERT OR IGNORE INTO fund_daily_return (fund_code, nav_date, return_pct, source)
SELECT
    curr.fund_code,
    curr.nav_date,
    ROUND((curr.unit_nav - prev.unit_nav) / prev.unit_nav * 100, 4),
    curr.source
FROM fund_nav curr
JOIN fund_nav prev ON curr.fund_code = prev.fund_code
    AND curr.nav_date = prev.nav_date  -- placeholder, will set dynamically
    AND curr.source = prev.source
"""


class SQLiteStore:
    """SQLite storage for fund data with the reorganized schema.

    Auto-creates tables on first use. Context manager required.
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

    # ── fund_basic ──────────────────────────────────────────────────

    def upsert_basic(self, record: dict[str, Any]) -> None:
        conn = self._ensure_open()
        conn.execute(
            """INSERT INTO fund_basic
                   (fund_code, fund_name, fund_type, risk_level, nav_type,
                    category, sub_category, discover_source, is_valid, status, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
               ON CONFLICT(fund_code) DO UPDATE SET
                   fund_name       = COALESCE(excluded.fund_name, fund_name),
                   fund_type       = COALESCE(excluded.fund_type, fund_type),
                   risk_level      = COALESCE(excluded.risk_level, risk_level),
                   nav_type        = COALESCE(excluded.nav_type, nav_type),
                   category        = COALESCE(excluded.category, category),
                   sub_category    = COALESCE(excluded.sub_category, sub_category),
                   discover_source = COALESCE(excluded.discover_source, discover_source),
                   is_valid        = COALESCE(excluded.is_valid, is_valid),
                   status          = COALESCE(excluded.status, status),
                   updated_at      = datetime('now')""",
            (
                record.get("fund_code"),
                record.get("fund_name"),
                record.get("fund_type"),
                record.get("risk_level"),
                record.get("nav_type", "unit"),
                record.get("category"),
                record.get("sub_category"),
                record.get("discover_source"),
                record.get("is_valid", 1),
                record.get("status", "active"),
            ),
        )
        conn.commit()

    def seed_batch(self, records: list[dict[str, Any]]) -> int:
        """Batch insert fund codes from discovery sources.

        Each record: {fund_code, fund_name, fund_type, category, discover_source}
        Only inserts if fund_code doesn't exist yet (INSERT OR IGNORE style).
        """
        conn = self._ensure_open()
        count = 0
        for rec in records:
            nav_type_map = {"货币型": "money_market", "债券型": "bond"}
            nav_t = nav_type_map.get(rec.get("fund_type", ""), "unit")
            conn.execute(
                """INSERT OR IGNORE INTO fund_basic
                       (fund_code, fund_name, fund_type, nav_type, category, discover_source, status)
                   VALUES (?, ?, ?, ?, ?, ?, 'active')""",
                (
                    rec.get("fund_code"),
                    rec.get("fund_name") or "(待获取)",
                    rec.get("fund_type"),
                    nav_t,
                    rec.get("category"),
                    rec.get("discover_source", "manual"),
                ),
            )
            count += 1
        conn.commit()
        return count

    def mark_invalid(self, codes: list[str]) -> int:
        """Mark fund codes as invalid (failed validation)."""
        conn = self._ensure_open()
        for code in codes:
            conn.execute(
                "UPDATE fund_basic SET is_valid = 0, status = 'inactive' WHERE fund_code = ?",
                (code,),
            )
        conn.commit()
        return len(codes)

    def get_basic(self, code: str) -> dict[str, Any] | None:
        cols = ["fund_code", "fund_name", "fund_type", "risk_level",
                "mgmt_company", "nav_type", "category", "sub_category",
                "discover_source", "is_valid", "status", "created_at", "updated_at"]
        row = self._ensure_open().execute(
            "SELECT fund_code, fund_name, fund_type, risk_level, "
            "mgmt_company, nav_type, category, sub_category, "
            "discover_source, is_valid, status, created_at, updated_at "
            "FROM fund_basic WHERE fund_code = ?", (code,)
        ).fetchone()
        if row is None:
            return None
        return dict(zip(cols, row))

    def get_active_codes(self) -> list[str]:
        rows = self._ensure_open().execute(
            "SELECT fund_code FROM fund_basic WHERE status = 'active'"
        ).fetchall()
        return [r[0] for r in rows]

    def get_codes_by_category(self, category: str) -> list[str]:
        rows = self._ensure_open().execute(
            "SELECT fund_code FROM fund_basic WHERE category = ? AND status = 'active'",
            (category,),
        ).fetchall()
        return [r[0] for r in rows]

    def get_codes_missing_fund_type(self) -> list[str]:
        rows = self._ensure_open().execute(
            "SELECT fund_code FROM fund_basic WHERE status='active' AND fund_type IS NULL"
        ).fetchall()
        return [r[0] for r in rows]

    def get_codes_missing_nav(self) -> list[str]:
        rows = self._ensure_open().execute(
            """SELECT fb.fund_code FROM fund_basic fb
               LEFT JOIN fund_nav fn ON fb.fund_code = fn.fund_code AND fn.source = 'sina_nav'
               WHERE fb.status = 'active' AND fn.fund_code IS NULL"""
        ).fetchall()
        return [r[0] for r in rows]

    def get_registry_stats(self) -> dict[str, int]:
        conn = self._ensure_open()
        total = conn.execute("SELECT COUNT(*) FROM fund_basic").fetchone()[0]
        active = conn.execute("SELECT COUNT(*) FROM fund_basic WHERE status = 'active'").fetchone()[0]
        by_source = conn.execute(
            "SELECT discover_source, COUNT(*) FROM fund_basic WHERE status = 'active' GROUP BY discover_source"
        ).fetchall()
        by_category = conn.execute(
            "SELECT COALESCE(category, 'unknown'), COUNT(*) FROM fund_basic WHERE status = 'active' GROUP BY category"
        ).fetchall()
        return {
            "total": total,
            "active": active,
            "by_source": dict(by_source),
            "by_category": dict(by_category),
        }

    def seed_codes(self, codes: list[str]) -> int:
        count = 0
        for code in codes:
            if len(code) == 6 and code.isdigit():
                self._ensure_open().execute(
                    """INSERT OR IGNORE INTO fund_basic
                           (fund_code, fund_name, nav_type, status)
                       VALUES (?, '(待获取)', 'unit', 'active')""",
                    (code,),
                )
                count += 1
        self._ensure_open().commit()
        return count

    # ── fund_nav ────────────────────────────────────────────────────

    def upsert_nav(self, records: list[dict[str, Any]]) -> int:
        conn = self._ensure_open()
        count = 0
        for rec in records:
            nav_type = rec.get("nav_type", "unit")
            unit = rec.get("unit_nav")
            acc = rec.get("accumulated_nav")
            inc = rec.get("income_per_10k")
            ann = rec.get("annualized_7d")

            # Auto-detect money market: if no unit_nav but has income_per_10k
            if unit is None and inc is not None:
                nav_type = "money_market"

            conn.execute(
                """INSERT OR IGNORE INTO fund_nav
                       (fund_code, nav_date, nav_type, unit_nav, accumulated_nav,
                        income_per_10k, annualized_7d, source)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    rec.get("fund_code"),
                    rec.get("nav_date"),
                    nav_type,
                    unit,
                    acc,
                    inc,
                    ann,
                    rec.get("source"),
                ),
            )
            count += 1

        conn.commit()

        # Calculate daily returns for regular funds
        if count > 0:
            for rec in records:
                if rec.get("unit_nav") is not None:
                    code = rec.get("fund_code")
                    date = rec.get("nav_date")
                    src = rec.get("source")
                    # Find previous NAV date and calculate return
                    prev = conn.execute(
                        """SELECT unit_nav FROM fund_nav
                           WHERE fund_code = ? AND nav_date < ?
                             AND source = ? AND nav_type = 'unit'
                           ORDER BY nav_date DESC LIMIT 1""",
                        (code, date, src),
                    ).fetchone()
                    curr_val = unit or rec.get("unit_nav")
                    if prev and curr_val:
                        prev_val = float(prev[0])
                        if prev_val > 0:
                            pct = round((curr_val - prev_val) / prev_val * 100, 4)
                            conn.execute(
                                """INSERT OR IGNORE INTO fund_daily_return
                                       (fund_code, nav_date, return_pct, source)
                                   VALUES (?, ?, ?, ?)""",
                                (code, date, pct, src),
                            )
            conn.commit()

        return count

    # ── raw_response ────────────────────────────────────────────────

    def save_raw(self, response: dict[str, Any]) -> None:
        body = response.get("response_body", "")
        body_hash = hashlib.sha256(body.encode()).hexdigest()[:16]
        self._ensure_open().execute(
            """INSERT INTO raw_response
                   (fund_code, endpoint, source, url, http_status, page,
                    response_body, response_hash)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                response.get("fund_code"),
                response.get("endpoint"),
                response.get("source"),
                response.get("url"),
                response.get("http_status"),
                response.get("page", 1),
                body,
                body_hash,
            ),
        )
        self._ensure_open().commit()

    # ── fetch_log ───────────────────────────────────────────────────

    def log_start(self, fund_code: str, task: str) -> int:
        cur = self._ensure_open().execute(
            "INSERT INTO fetch_log (fund_code, task, status) VALUES (?, ?, 'running')",
            (fund_code, task),
        )
        self._ensure_open().commit()
        return cur.lastrowid

    def log_finish(self, log_id: int, status: str, nav_records: int = 0, error_msg: str = "") -> None:
        self._ensure_open().execute(
            """UPDATE fetch_log SET
                   status = ?, nav_records = ?, error_msg = ?,
                   finished_at = datetime('now')
               WHERE id = ?""",
            (status, nav_records, error_msg, log_id),
        )
        self._ensure_open().commit()
