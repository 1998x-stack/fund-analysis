import pytest
from src.parsers.jsonp import parse_json_or_jsonp


class TestParseJsonOrJsonp:
    def test_plain_json(self) -> None:
        result = parse_json_or_jsonp('{"a": 1}')
        assert result == {"a": 1}

    def test_jsonp_simple(self) -> None:
        result = parse_json_or_jsonp('callback({"a": 1})')
        assert result == {"a": 1}

    def test_jsonp_with_semicolon(self) -> None:
        result = parse_json_or_jsonp('callback({"a": 1});')
        assert result == {"a": 1}

    def test_jsonp_nested_function_name(self) -> None:
        result = parse_json_or_jsonp('__jp3_callback({"result": {"data": 1}});')
        assert result == {"result": {"data": 1}}

    def test_not_json_or_jsonp(self) -> None:
        with pytest.raises(ValueError, match="neither valid JSON nor valid JSONP"):
            parse_json_or_jsonp("this is just text")

    def test_empty_string(self) -> None:
        with pytest.raises(ValueError):
            parse_json_or_jsonp("")
