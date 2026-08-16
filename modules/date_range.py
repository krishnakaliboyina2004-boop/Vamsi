"""
Date range validation and segmentation for CSI downloads.

The Income Tax e-Filing portal allows a maximum 24-month payment-date
window per CSI download (spec section 7). Longer requested periods must be
split into permissible sub-ranges rather than attempted in one call
(spec section 8).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta


class DateRangeError(ValueError):
    pass


@dataclass(frozen=True)
class DateRange:
    from_date: date
    to_date: date

    def as_dict(self) -> dict:
        return {
            "from_date": self.from_date.isoformat(),
            "to_date": self.to_date.isoformat(),
        }


def _add_months(d: date, months: int) -> date:
    month_index = d.month - 1 + months
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    # clamp day to the last valid day of the resulting month
    if month == 12:
        next_month_first = date(year + 1, 1, 1)
    else:
        next_month_first = date(year, month + 1, 1)
    last_day_of_month = (next_month_first - timedelta(days=1)).day
    day = min(d.day, last_day_of_month)
    return date(year, month, day)


def months_between(from_date: date, to_date: date) -> float:
    """Approximate whole+fractional months spanned by the range (inclusive)."""
    days = (to_date - from_date).days + 1
    return days / 30.4375


def validate_basic(from_date: date, to_date: date) -> None:
    if from_date > to_date:
        raise DateRangeError("From Date must not be after To Date.")


def split_into_permissible_ranges(
    from_date: date, to_date: date, max_months: int = 24
) -> list[DateRange]:
    """
    Split [from_date, to_date] into consecutive sub-ranges, each spanning at
    most `max_months` months, per spec section 8's bulk-download logic.
    Never silently drops any part of the requested period.
    """
    validate_basic(from_date, to_date)

    ranges: list[DateRange] = []
    segment_start = from_date
    while segment_start <= to_date:
        candidate_end = _add_months(segment_start, max_months) - timedelta(days=1)
        segment_end = min(candidate_end, to_date)
        ranges.append(DateRange(segment_start, segment_end))
        segment_start = segment_end + timedelta(days=1)
    return ranges


def exceeds_max_range(from_date: date, to_date: date, max_months: int = 24) -> bool:
    validate_basic(from_date, to_date)
    return months_between(from_date, to_date) > max_months
