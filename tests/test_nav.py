from src.parsers.nav import parse_nav_page


def test_parse_regular_fund_table() -> None:
    html = """<html><body><table>
        <tr><th>日期</th><th>单位净值</th><th>累计净值</th><th>日增长率</th></tr>
        <tr><td>2026-07-16</td><td>1.5230</td><td>1.4430</td><td>0.12%</td></tr>
        <tr><td>2026-07-15</td><td>1.5210</td><td>1.4410</td><td>-0.05%</td></tr>
    </table></body></html>"""
    records = parse_nav_page(html)
    assert len(records) == 2
    assert records[0]["nav_date"] == "2026-07-16"
    assert records[0]["unit_nav"] == 1.523
    assert records[0]["accumulated_nav"] == 1.443
    assert records[0]["daily_growth_rate"] == 0.12


def test_parse_empty_html() -> None:
    records = parse_nav_page("<html></html>")
    assert records == []


def test_parse_no_table() -> None:
    html = "<html><body><p>暂无数据</p></body></html>"
    records = parse_nav_page(html)
    assert records == []
