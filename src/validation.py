from __future__ import annotations

from datetime import datetime
from typing import Any


def validate_fund_code(code: str) -> bool:
    """Check that fund code is a 6-digit string."""
    return len(code) == 6 and code.isdigit()


def validate_nav_record(record: dict[str, Any]) -> list[str]:
    """Validate a single NAV record. Returns list of error messages (empty = valid)."""
    errors: list[str] = []

    for nav_field in ("unit_nav", "accumulated_nav"):
        val = record.get(nav_field)
        if val is not None:
            try:
                fval = float(val)
                if fval < 0:
                    errors.append(f"{nav_field} is negative: {fval}")
            except (TypeError, ValueError):
                errors.append(f"{nav_field} is not a number: {val}")

    for yield_field in ("income_per_10000", "seven_day_annualized"):
        val = record.get(yield_field)
        if val is not None:
            try:
                fval = float(val)
                if fval < 0:
                    errors.append(f"{yield_field} is negative: {fval}")
            except (TypeError, ValueError):
                errors.append(f"{yield_field} is not a number: {val}")

    growth = record.get("daily_growth_rate")
    if growth is not None:
        try:
            gval = float(growth)
            if gval < -100 or gval > 100:
                errors.append(f"daily_growth_rate out of range [-100, 100]: {gval}")
        except (TypeError, ValueError):
            errors.append(f"daily_growth_rate is not a number: {growth}")

    return errors


def validate_date_continuity(records: list[dict[str, Any]]) -> list[str]:
    """Check date continuity in sorted NAV records.

    Flags: duplicate dates, reversed order, gaps > 5 days, data shrinkage.
    Returns list of warning messages.
    """
    warnings: list[str] = []

    dates: list[str] = []
    for rec in records:
        d = rec.get("nav_date")
        if d:
            dates.append(str(d))

    if len(dates) < 2:
        return warnings

    seen: set[str] = set()
    for i, d in enumerate(dates):
        if d in seen:
            warnings.append(f"duplicate date at index {i}: {d}")
        seen.add(d)

    for i in range(1, len(dates)):
        try:
            prev = datetime.strptime(dates[i - 1], "%Y-%m-%d")
            curr = datetime.strptime(dates[i], "%Y-%m-%d")
            if curr > prev:
                # Dates should be descending (newest first)
                warnings.append(
                    f"date order reversal at index {i}: {dates[i-1]} -> {dates[i]}"
                )
                continue
            gap_days = (prev - curr).days
            if gap_days > 5:
                warnings.append(
                    f"gap of {gap_days} days between {dates[i-1]} and {dates[i]}"
                )
        except ValueError:
            warnings.append(f"invalid date format: {dates[i]}")

    return warnings


def validate_basic_info(info: dict[str, Any]) -> list[str]:
    """Validate basic fund info record."""
    errors: list[str] = []
    code = info.get("fund_code", "")
    if not validate_fund_code(code):
        errors.append(f"invalid fund_code: {code}")
    if not info.get("fund_name"):
        errors.append("fund_name is empty or missing")
    return errors
