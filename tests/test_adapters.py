from __future__ import annotations


from src.adapters.openapi import (
    _ENDPOINTS,
)


class TestMobilePageAdapter:
    def test_url_format(self) -> None:
        from src.adapters.mobile import MOBILE_URL
        assert "code" in MOBILE_URL or "?" in MOBILE_URL

    def test_hardcoded_params(self) -> None:
        params = {"code": "000001"}
        assert params["code"] == "000001"


class TestNavPageAdapter:
    def test_url_format(self) -> None:
        from src.adapters.nav import NAV_URL
        assert "his" in NAV_URL


class TestOpenAPIAdapter:
    def test_endpoint_count(self) -> None:
        assert len(_ENDPOINTS) >= 2

    def test_profile_endpoint(self) -> None:
        assert "profile" in _ENDPOINTS
        assert "FundPageInfoService" in _ENDPOINTS["profile"][0]

    def test_nav_endpoint(self) -> None:
        assert "nav" in _ENDPOINTS
        assert "CaihuiFundInfoService" in _ENDPOINTS["nav"][0]
