from src.parsers.mobile import parse_fund_basic_info


def test_parse_basic_info() -> None:
    html = """<html><head><title>华夏成长混合A(000001)_基金行情_新浪财经_新浪网</title></head><body>
        <div>混合型</div>
        <span>中高风险</span>
    </body></html>"""
    result = parse_fund_basic_info(html, "000001")
    assert result["fund_code"] == "000001"
    assert result["fund_name"] == "华夏成长混合A"
    assert result["fund_type"] == "混合型"
    assert result["risk_level"] == "中高风险"


def test_parse_no_type_found() -> None:
    html = """<html><head><title>未知基金(999999)_基金行情_新浪财经_新浪网</title></head><body>
    </body></html>"""
    result = parse_fund_basic_info(html, "999999")
    assert result["fund_code"] == "999999"
    assert result["fund_name"] == "未知基金"
    assert result["fund_type"] is None
    assert result["risk_level"] is None


def test_parse_code_mismatch() -> None:
    """If the HTML contains a different code, don't capture the name."""
    html = """<html><head><title>华夏成长混合A(000001)_基金行情_新浪财经_新浪网</title></head><body>
    </body></html>"""
    result = parse_fund_basic_info(html, "999999")
    assert result["fund_name"] is None


def test_parse_no_title() -> None:
    """No <title> tag means name stays None."""
    html = "<html><body><p>no title</p></body></html>"
    result = parse_fund_basic_info(html, "000001")
    assert result["fund_name"] is None
