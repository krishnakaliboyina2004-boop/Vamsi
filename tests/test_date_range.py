from datetime import date

import pytest

from modules.date_range import (
    DateRangeError,
    exceeds_max_range,
    split_into_permissible_ranges,
    validate_basic,
)


def test_validate_basic_rejects_inverted_range():
    with pytest.raises(DateRangeError):
        validate_basic(date(2024, 5, 1), date(2024, 1, 1))


def test_validate_basic_allows_equal_dates():
    validate_basic(date(2024, 1, 1), date(2024, 1, 1))


def test_within_limit_produces_single_segment():
    segments = split_into_permissible_ranges(date(2024, 1, 1), date(2024, 6, 30))
    assert len(segments) == 1
    assert segments[0].from_date == date(2024, 1, 1)
    assert segments[0].to_date == date(2024, 6, 30)


def test_36_month_range_splits_into_two_segments_without_gaps_or_overlap():
    segments = split_into_permissible_ranges(date(2024, 4, 1), date(2027, 3, 31), max_months=24)
    assert len(segments) == 2
    assert segments[0].from_date == date(2024, 4, 1)
    assert segments[0].to_date == date(2026, 3, 31)
    assert segments[1].from_date == date(2026, 4, 1)
    assert segments[1].to_date == date(2027, 3, 31)
    # no gap between segments
    assert (segments[1].from_date - segments[0].to_date).days == 1


def test_exceeds_max_range_flags_long_periods():
    assert exceeds_max_range(date(2022, 1, 1), date(2025, 1, 1)) is True
    assert exceeds_max_range(date(2024, 1, 1), date(2024, 6, 1)) is False
