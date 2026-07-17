from src.parsers.openapi import parse_openapi_nav, parse_openapi_profile


def test_openapi_nav() -> None:
    data = {
        "result": {
            "data": [
                {"日期": "2026-07-16", "单位净值": "1.523", "累计净值": "1.443", "日增长率": "0.12"},
                {"日期": "2026-07-15", "单位净值": "1.521", "累计净值": "1.441", "日增长率": "-0.05"},
            ]
        }
    }
    records = parse_openapi_nav(data)
    assert len(records) == 2
    assert records[0]["nav_date"] == "2026-07-16"
    assert records[0]["unit_nav"] == 1.523


def test_openapi_nav_empty() -> None:
    assert parse_openapi_nav({}) == []


def test_openapi_profile() -> None:
    data = {
        "result": {
            "data": [{"fund_code": "000001", "fund_name": "华夏成长混合A", "fund_type": "混合型", "risk_level": "中高风险"}]
        }
    }
    profile = parse_openapi_profile(data)
    assert profile["fund_code"] == "000001"
    assert profile["fund_name"] == "华夏成长混合A"


def test_openapi_profile_empty() -> None:
    assert parse_openapi_profile({}) == {}
