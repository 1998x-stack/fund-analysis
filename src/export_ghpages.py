"""Export SQLite data to static JSON files for GitHub Pages deployment."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent.parent
DEFAULT_CFG = HERE / "config.yaml"
OUTPUT_DIR = HERE / "ghpages" / "data"


def load_config(path: Path = DEFAULT_CFG) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_conn() -> sqlite3.Connection | None:
    cfg = load_config()
    db_path_str = cfg["storage"]["sqlite_path"]
    db_path = Path(db_path_str)
    if not db_path.is_absolute():
        db_path = (HERE / db_path).resolve()
    if not db_path.exists():
        print(f"Database not found at {db_path}, skipping export")
        return None
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def export_stats(conn: sqlite3.Connection) -> dict:
    total = conn.execute("SELECT COUNT(*) FROM fund_basic WHERE status='active'").fetchone()[0]
    with_nav = conn.execute(
        "SELECT COUNT(DISTINCT fund_code) FROM fund_nav"
    ).fetchone()[0]
    cat_rows = conn.execute(
        "SELECT COALESCE(category, 'unknown') AS cat, COUNT(*) AS cnt "
        "FROM fund_basic WHERE status='active' GROUP BY cat"
    ).fetchall()
    type_rows = conn.execute(
        "SELECT COALESCE(fund_type, '未知') AS ft, COUNT(*) AS cnt "
        "FROM fund_basic WHERE status='active' GROUP BY ft"
    ).fetchall()
    nav_range = conn.execute(
        "SELECT MIN(nav_date) AS d1, MAX(nav_date) AS d2 FROM fund_nav"
    ).fetchone()
    ret_range = conn.execute(
        "SELECT MIN(nav_date) AS d1, MAX(nav_date) AS d2 FROM fund_daily_return"
    ).fetchone()
    total_ret = conn.execute("SELECT COUNT(*) FROM fund_daily_return").fetchone()[0]

    return {
        "total_funds": total,
        "funds_with_nav": with_nav,
        "total_nav_records": conn.execute("SELECT COUNT(*) FROM fund_nav").fetchone()[0],
        "total_return_records": total_ret,
        "nav_date_range": {"min": nav_range["d1"], "max": nav_range["d2"]},
        "return_date_range": {"min": ret_range["d1"], "max": ret_range["d2"]},
        "by_category": {r["cat"]: r["cnt"] for r in cat_rows},
        "by_type": {r["ft"]: r["cnt"] for r in type_rows},
    }


def export_funds(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT fund_code, fund_name, fund_type, risk_level, "
        "mgmt_company, nav_type, category, sub_category, is_valid, status "
        "FROM fund_basic WHERE status='active' "
        "ORDER BY fund_code"
    ).fetchall()
    return [dict(r) for r in rows]


def export_fund_categories(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT COALESCE(category, 'unknown') AS cat, "
        "COALESCE(fund_type, '未知') AS ft, "
        "COUNT(*) AS cnt "
        "FROM fund_basic WHERE status='active' "
        "GROUP BY cat, ft ORDER BY cnt DESC"
    ).fetchall()
    return [dict(r) for r in rows]


def export_nav(conn: sqlite3.Connection, out_dir: Path) -> int:
    codes = [
        r["fund_code"]
        for r in conn.execute(
            "SELECT DISTINCT fund_code FROM fund_nav ORDER BY fund_code"
        ).fetchall()
    ]
    nav_dir = out_dir / "nav"
    nav_dir.mkdir(parents=True, exist_ok=True)
    for code in codes:
        rows = conn.execute(
            "SELECT nav_date, nav_type, unit_nav, accumulated_nav, "
            "income_per_10k, annualized_7d "
            "FROM fund_nav WHERE fund_code=? ORDER BY nav_date ASC",
            (code,),
        ).fetchall()
        payload = {"fund_code": code, "records": [dict(r) for r in rows]}
        (nav_dir / f"{code}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return len(codes)


def export_returns(conn: sqlite3.Connection, out_dir: Path) -> int:
    codes = [
        r["fund_code"]
        for r in conn.execute(
            "SELECT DISTINCT fund_code FROM fund_daily_return ORDER BY fund_code"
        ).fetchall()
    ]
    ret_dir = out_dir / "returns"
    ret_dir.mkdir(parents=True, exist_ok=True)
    for code in codes:
        rows = conn.execute(
            "SELECT nav_date, return_pct, source "
            "FROM fund_daily_return WHERE fund_code=? ORDER BY nav_date ASC",
            (code,),
        ).fetchall()
        payload = {"fund_code": code, "records": [dict(r) for r in rows]}
        (ret_dir / f"{code}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return len(codes)


def main() -> None:
    out_dir = OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    conn = get_conn()
    if conn is None:
        return

    try:
        stats = export_stats(conn)
        (out_dir / "stats.json").write_text(
            json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"stats.json — {json.dumps(stats, ensure_ascii=False)}")

        funds = export_funds(conn)
        (out_dir / "funds.json").write_text(
            json.dumps(funds, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"funds.json — {len(funds)} funds")

        cats = export_fund_categories(conn)
        (out_dir / "fund_categories.json").write_text(
            json.dumps(cats, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"fund_categories.json — {len(cats)} categories")

        nav_count = export_nav(conn, out_dir)
        print(f"nav/ — {nav_count} funds")

        ret_count = export_returns(conn, out_dir)
        print(f"returns/ — {ret_count} funds")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
