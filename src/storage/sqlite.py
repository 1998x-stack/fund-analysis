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
