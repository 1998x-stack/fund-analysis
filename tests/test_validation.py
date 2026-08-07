from src.validation import (
    validate_basic_info,
    validate_date_continuity,
    validate_fund_code,
    validate_nav_record,
)


class TestValidateFundCode:
    def test_valid_code(self) -> None:
        assert validate_fund_code("000001") is True

    def test_too_short(self) -> None:
        assert validate_fund_code("12345") is False

    def test_too_long(self) -> None:
        assert validate_fund_code("1234567") is False

    def test_contains_letters(self) -> None:
        assert validate_fund_code("12345a") is False


class TestValidateNavRecord:
    def test_valid_regular_fund(self) -> None:
        errors = validate_nav_record({
            "unit_nav": 1.5,
            "accumulated_nav": 1.8,
            "daily_growth_rate": 0.5,
        })
        assert errors == []

    def test_negative_nav(self) -> None:
        errors = validate_nav_record({"unit_nav": -1.0})
        assert len(errors) >= 1
        assert "negative" in errors[0]

    def test_growth_rate_out_of_range(self) -> None:
        errors = validate_nav_record({"daily_growth_rate": 200})
        assert len(errors) >= 1

    def test_money_market_valid(self) -> None:
        errors = validate_nav_record({
            "income_per_10000": 0.5,
            "seven_day_annualized": 1.5,
        })
        assert errors == []

    def test_none_values_are_valid(self) -> None:
        errors = validate_nav_record({
            "unit_nav": None,
            "accumulated_nav": None,
            "daily_growth_rate": None,
        })
        assert errors == []


class TestValidateDateContinuity:
    def test_no_warnings_for_single_record(self) -> None:
        warnings = validate_date_continuity([{"nav_date": "2026-07-16"}])
        assert warnings == []

    def test_duplicate_date(self) -> None:
        warnings = validate_date_continuity([
            {"nav_date": "2026-07-16"},
            {"nav_date": "2026-07-16"},
        ])
        assert len(warnings) >= 1
        assert "duplicate" in warnings[0]

    def test_reversed_order(self) -> None:
        warnings = validate_date_continuity([
            {"nav_date": "2026-07-15"},
            {"nav_date": "2026-07-16"},  # later date after earlier = reversal
        ])
        assert len(warnings) >= 1
        assert "reversal" in warnings[0]


class TestValidateBasicInfo:
    def test_valid_info(self) -> None:
        errors = validate_basic_info({
            "fund_code": "000001",
            "fund_name": "华夏成长混合A",
        })
        assert errors == []

    def test_missing_name(self) -> None:
        errors = validate_basic_info({"fund_code": "000001"})
        assert len(errors) >= 1

    def test_invalid_code(self) -> None:
        errors = validate_basic_info({
            "fund_code": "123",
            "fund_name": "test",
        })
        assert len(errors) >= 1
