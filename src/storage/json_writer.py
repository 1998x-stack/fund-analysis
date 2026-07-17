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
