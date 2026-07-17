from __future__ import annotations

import httpx
import pytest
import respx

from src.crawler import CrawlerConfig, SinaFundClient


@pytest.fixture
def respx_mock() -> respx.MockRouter:
    with respx.mock as mock:
        yield mock


class TestCrawlerConfig:
    def test_defaults(self) -> None:
        config = CrawlerConfig()
        assert config.concurrency == 3
        assert config.timeout_seconds == 20.0
        assert config.max_retries == 4


class TestSinaFundClient:
    @pytest.mark.asyncio
    async def test_client_context_manager(self) -> None:
        async with SinaFundClient() as client:
            assert client._client is not None
        # Client should be closed after exit

    @pytest.mark.asyncio
    async def test_get_text_success(self, respx_mock) -> None:
        respx_mock.get("https://example.com/test").respond(
            200, text="hello world"
        )
        async with SinaFundClient(CrawlerConfig(max_retries=1)) as client:
            result = await client.get_text("https://example.com/test")
            assert result == "hello world"

    @pytest.mark.asyncio
    async def test_retry_on_503(self, respx_mock) -> None:
        route = respx_mock.get("https://example.com/retry")
        route.side_effect = [
            httpx.Response(503),
            httpx.Response(503),
            httpx.Response(200, text="ok"),
        ]
        async with SinaFundClient(CrawlerConfig(max_retries=3, min_interval=0.01, max_interval=0.02)) as client:
            result = await client.get_text("https://example.com/retry")
            assert result == "ok"
            assert route.call_count == 3

    @pytest.mark.asyncio
    async def test_consecutive_403_pauses_domain(self, respx_mock) -> None:
        route = respx_mock.get("https://example.com/forbidden")
        route.respond(403)
        async with SinaFundClient(CrawlerConfig(max_retries=1, min_interval=0.01, max_interval=0.02)) as client:
            with pytest.raises(RuntimeError, match="domain paused"):
                for _ in range(4):
                    try:
                        await client.get_text("https://example.com/forbidden")
                    except RuntimeError:
                        raise
                    except httpx.HTTPStatusError:
                        pass
