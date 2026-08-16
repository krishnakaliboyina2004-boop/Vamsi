"""
Duplicate challan detection (spec section 12).

Duplicates are flagged, never deleted. The composite key mirrors what the
department itself treats as identifying a challan.
"""
from __future__ import annotations

from collections import defaultdict

from modules.csi_extractor import ChallanRecord


def _composite_key(record: ChallanRecord) -> tuple:
    return (
        (record.bsr_code or "").strip().upper(),
        (record.challan_serial_no or "").strip().upper(),
        (record.date_of_payment or "").strip(),
        round(record.total_amount, 2) if record.total_amount is not None else None,
    )


def mark_duplicates(records: list[ChallanRecord]) -> list[ChallanRecord]:
    """
    Mutates and returns `records` with `is_duplicate_candidate` set on every
    occurrence after the first sharing a composite key. The first occurrence
    (the "original") is left untouched.
    """
    seen: dict[tuple, int] = defaultdict(int)
    for record in records:
        key = _composite_key(record)
        if key[0] and key[1] and key[2]:  # only flag when key is meaningful
            seen[key] += 1
            if seen[key] > 1:
                record.is_duplicate_candidate = True
    return records


def duplicate_count(records: list[ChallanRecord]) -> int:
    return sum(1 for r in records if r.is_duplicate_candidate)
