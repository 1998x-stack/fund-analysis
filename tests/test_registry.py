from src.registry import CODE_PATTERN


class TestCodePattern:
    def test_matches_six_digit_code(self) -> None:
        matches = CODE_PATTERN.findall("基金代码 000001 和 510300")
        assert matches == ["000001", "510300"]

    def test_no_false_positive_on_longer_numbers(self) -> None:
        matches = CODE_PATTERN.findall("价格 1234567 单价 100")
        assert matches == []

    def test_no_match_on_short_numbers(self) -> None:
        matches = CODE_PATTERN.findall("代码 12345 和 6789")
        assert matches == []

    def test_ignores_non_digit_chars(self) -> None:
        matches = CODE_PATTERN.findall("abc123def456ghi")
        # Should match because 6 consecutive digits exist
        assert len(matches) == 0  # No 6 consecutive digits here
