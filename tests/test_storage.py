import json
import sqlite3
import tempfile
from pathlib import Path

from src.storage.sqlite import SQLiteStore
from src.storage.json_writer import JsonWriter


class TestSQLiteStore:
    def test_create_tables(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as f:
            with SQLiteStore(f.name):
                conn = sqlite3.connect(f.name)
                tables = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
                ).fetchall()
                table_names = [t[0] for t in tables]
                assert "fund_basic" in table_names
                assert "fund_nav" in table_names
                assert "fund_daily_return" in table_names
                assert "fund_holding" in table_names
                assert "raw_response" in table_names
                assert "fetch_log" in table_names
                conn.close()

    def test_upsert_basic(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as f:
            with SQLiteStore(f.name) as store:
                store.upsert_basic({
                    "fund_code": "000001",
                    "fund_name": "华夏成长混合A",
                    "fund_type": "混合型",
                    "risk_level": "中高风险",
                })
                row = sqlite3.connect(f.name).execute(
                    "SELECT fund_code, fund_name, fund_type FROM fund_basic"
                ).fetchone()
                assert row[0] == "000001"
                assert row[1] == "华夏成长混合A"
                assert row[2] == "混合型"

    def test_seed_codes(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as f:
            with SQLiteStore(f.name) as store:
                count = store.seed_codes(["000001", "000002"])
                assert count == 2
                codes = store.get_active_codes()
                assert "000001" in codes

    def test_get_basic(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as f:
            with SQLiteStore(f.name) as store:
                store.upsert_basic({"fund_code": "000001", "fund_name": "test"})
                basic = store.get_basic("000001")
                assert basic is not None
                assert basic["fund_name"] == "test"
                assert store.get_basic("999999") is None

    def test_upsert_nav(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as f:
            with SQLiteStore(f.name) as store:
                store.upsert_basic({"fund_code": "000001", "fund_name": "test"})
                count = store.upsert_nav([
                    {"fund_code": "000001", "nav_date": "2026-07-16", "unit_nav": 1.523, "source": "sina_nav"},
                ])
                assert count == 1

    def test_save_raw(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as f:
            with SQLiteStore(f.name) as store:
                store.save_raw({
                    "fund_code": "000001",
                    "endpoint": "nav_page",
                    "source": "sina_nav",
                    "url": "https://stocks.sina.cn/fund/his?code=000001",
                    "http_status": 200,
                    "response_body": "<html>data</html>",
                })
                row = sqlite3.connect(f.name).execute(
                    "SELECT fund_code, http_status, endpoint FROM raw_response"
                ).fetchone()
                assert row[0] == "000001"
                assert row[1] == 200

    def test_fetch_log(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as f:
            with SQLiteStore(f.name) as store:
                lid = store.log_start("000001", "fetch_all")
                assert lid is not None
                store.log_finish(lid, "success", nav_records=10)
                row = sqlite3.connect(f.name).execute(
                    "SELECT status, nav_records FROM fetch_log WHERE id = ?", (lid,)
                ).fetchone()
                assert row[0] == "success"
                assert row[1] == 10

    def test_get_codes_missing_fund_type(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as f:
            with SQLiteStore(f.name) as store:
                store.upsert_basic({"fund_code": "000001", "fund_name": "a", "fund_type": "混合型"})
                store.upsert_basic({"fund_code": "000002", "fund_name": "b"})
                store.upsert_basic({"fund_code": "000003", "fund_name": "c", "fund_type": "股票型"})
                missing = store.get_codes_missing_fund_type()
                assert missing == ["000002"]

    def test_get_codes_missing_nav(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as f:
            with SQLiteStore(f.name) as store:
                store.upsert_basic({"fund_code": "000001", "fund_name": "a"})
                store.upsert_basic({"fund_code": "000002", "fund_name": "b"})
                store.upsert_basic({"fund_code": "000003", "fund_name": "c"})
                store.upsert_nav([{"fund_code": "000001", "nav_date": "2026-07-16", "unit_nav": 1.0, "source": "sina_nav"}])
                store.upsert_nav([{"fund_code": "000003", "nav_date": "2026-07-16", "unit_nav": 1.0, "source": "other"}])
                missing = store.get_codes_missing_nav()
                assert "000002" in missing
                assert "000001" not in missing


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
