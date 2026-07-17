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
