from src.registry import fund_type_to_category, _parse_eastmoney_js, _parse_sinajs_response


class TestEastmoneyParser:
    def test_parse_basic(self) -> None:
        js_text = """var r = [["000001","HXCZ","华夏成长混合","混合型","hxczhh"],["510300","HS300","华泰柏瑞沪深300ETF","指数型","hs300"]];"""
        records = _parse_eastmoney_js(js_text)
        assert len(records) == 2
        assert records[0]["fund_code"] == "000001"
        assert records[0]["fund_name"] == "华夏成长混合"
        assert records[0]["fund_type"] == "混合型"
        assert records[0]["category"] == "mixed"

    def test_empty_list(self) -> None:
        records = _parse_eastmoney_js("var r = [];")
        assert records == []

    def test_type_mapping(self) -> None:
        assert fund_type_to_category("股票型") == "equity"
        assert fund_type_to_category("货币型") == "money_market"
        assert fund_type_to_category("债券型") == "bond"
        assert fund_type_to_category("未知类型") is None

    def test_deduplicates_codes(self) -> None:
        js_text = """var r = [["000001","A","基金A","股票型","a"],["000001","B","基金A","股票型","b"]];"""
        records = _parse_eastmoney_js(js_text)
        assert len(records) == 1

    def test_ignores_invalid_codes(self) -> None:
        js_text = """var r = [["abc","","",""],["12345","","",""],["000001","HX","华夏","混合型","hx"]];"""
        records = _parse_eastmoney_js(js_text)
        assert len(records) == 1
        assert records[0]["fund_code"] == "000001"


class TestParseSinajsResponse:
    def test_regular_fund(self) -> None:
        raw = 'var hq_str_f_000001="华夏成长混合A,1.403,3.976,1.46,2026-07-16,25.9234";'
        records = _parse_sinajs_response(raw)
        assert len(records) == 1
        assert records[0]["fund_code"] == "000001"
        assert records[0]["unit_nav"] == 1.403
        assert records[0]["accumulated_nav"] == 3.976
        assert records[0]["nav_date"] == "2026-07-16"

    def test_money_market(self) -> None:
        raw = 'var hq_str_f_519999="长信利息收益货币A,0.2291,0.844,,2026-07-16,695.17";'
        records = _parse_sinajs_response(raw)
        assert len(records) == 1
        assert records[0]["income_per_10k"] == 0.2291
        assert records[0]["annualized_7d"] == 0.844

    def test_empty_response(self) -> None:
        records = _parse_sinajs_response('var hq_str_f_999999="";')
        assert records == []

    def test_multi_fund(self) -> None:
        raw = (
            'var hq_str_f_000001="华夏成长混合A,1.403,3.976,1.46,2026-07-16,25.9234";\n'
            'var hq_str_f_000002="";\n'
            'var hq_str_f_510300="华泰柏瑞沪深300ETF,4.7485,2.0879,4.8336,2026-07-16,448.286";\n'
        )
        records = _parse_sinajs_response(raw)
        assert len(records) == 2
        assert records[0]["fund_code"] == "000001"
        assert records[1]["fund_code"] == "510300"
