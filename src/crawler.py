from __future__ import annotations

import asyncio
import json
import random
from dataclasses import dataclass
from typing import Any

import httpx


_USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
]


@dataclass(frozen=True)
class CrawlerConfig:
    """Rate-limiting and retry configuration for crawler."""

    concurrency: int = 3
    timeout_seconds: float = 20.0
    max_retries: int = 4
    min_interval: float = 0.3
    max_interval: float = 1.2


class SinaFundClient:
    """Async HTTPX client for Sina fund data, with rate limiting, retries and UA rotation."""

    def __init__(self, config: CrawlerConfig | None = None) -> None:
        self._config = config or CrawlerConfig()
        self._semaphore = asyncio.Semaphore(self._config.concurrency)
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self._config.timeout_seconds),
            follow_redirects=True,
            headers={
                "User-Agent": self._pick_ua(),
                "Accept": "application/json,text/plain,*/*",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Referer": "https://fund.sina.cn/",
            },
        )
        self._consecutive_403s: int = 0
        self._domain_paused: bool = False

    @staticmethod
    def _pick_ua() -> str:
        return random.choice(_USER_AGENTS)

    async def __aenter__(self) -> SinaFundClient:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any,
    ) -> None:
        await self._client.aclose()

    async def get_text(
        self,
        url: str,
        params: dict[str, Any] | None = None,
    ) -> str:
        """Fetch URL content with rate limiting and exponential backoff retry.

        Raises:
            httpx.HTTPStatusError: on 4xx/5xx after exhausting retries.
            httpx.TimeoutException: on timeout after exhausting retries.
            RuntimeError: when domain is paused due to 3 consecutive 403s.
        """
        if self._domain_paused:
            raise RuntimeError("domain paused due to consecutive 403s")

        async with self._semaphore:
            await asyncio.sleep(
                random.uniform(self._config.min_interval, self._config.max_interval)
            )

            for attempt in range(self._config.max_retries):
                try:
                    response = await self._client.get(url, params=params)

                    if response.status_code == 429:
                        raise httpx.HTTPStatusError(
                            "rate limited",
                            request=response.request,
                            response=response,
                        )

                    if response.status_code == 403:
                        self._consecutive_403s += 1
                        if self._consecutive_403s >= 3:
                            self._domain_paused = True
                            raise RuntimeError("domain paused due to consecutive 403s")
                        raise httpx.HTTPStatusError(
                            "forbidden",
                            request=response.request,
                            response=response,
                        )

                    self._consecutive_403s = 0

                    if response.status_code >= 500:
                        raise httpx.HTTPStatusError(
                            "server error",
                            request=response.request,
                            response=response,
                        )

                    response.raise_for_status()
                    return response.text

                except (httpx.TimeoutException, httpx.NetworkError):
                    if attempt + 1 >= self._config.max_retries:
                        raise

                except httpx.HTTPStatusError:
                    if attempt + 1 >= self._config.max_retries:
                        raise

                delay = min(2**attempt, 30) + random.uniform(0, 1)
                await asyncio.sleep(delay)

                self._client.headers.update({"User-Agent": self._pick_ua()})

        raise RuntimeError("unreachable request state")

    async def get_json(
        self,
        url: str,
        params: dict[str, Any] | None = None,
    ) -> Any:
        """Fetch URL and parse as JSON."""
        text = await self.get_text(url, params=params)
        return json.loads(text)
