from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from src.crawler import SinaFundClient
from src.storage.sqlite import SQLiteStore
from src.storage.json_writer import JsonWriter


class BaseAdapter(ABC):
    """Abstract base for Sina endpoint adapters.

    Each adapter knows the URL patterns, headers, and parsing strategy
    for one data source. It uses SinaFundClient for HTTP and writes
    to both SQLiteStore and JsonWriter.
    """

    def __init__(self, client: SinaFundClient) -> None:
        self._client = client

    @abstractmethod
    async def fetch_and_store(
        self,
        code: str,
        store: SQLiteStore,
        writer: JsonWriter,
    ) -> Any:
        """Fetch data for a fund code and store results."""
        ...
