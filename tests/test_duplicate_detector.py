from modules.csi_extractor import ChallanRecord
from modules.duplicate_detector import duplicate_count, mark_duplicates


def _rec(bsr, serial, date_, amount):
    return ChallanRecord(bsr_code=bsr, challan_serial_no=serial, date_of_payment=date_, total_amount=amount)


def test_mark_duplicates_flags_second_occurrence_only():
    records = [
        _rec("0510001", "000123", "15-07-2024", 10400.0),
        _rec("0510001", "000123", "15-07-2024", 10400.0),
        _rec("0510001", "000124", "20-08-2024", 5200.0),
    ]
    mark_duplicates(records)

    assert records[0].is_duplicate_candidate is False  # original preserved
    assert records[1].is_duplicate_candidate is True
    assert records[2].is_duplicate_candidate is False
    assert duplicate_count(records) == 1


def test_mark_duplicates_ignores_records_with_incomplete_key():
    records = [
        _rec(None, "000123", "15-07-2024", 10400.0),
        _rec(None, "000123", "15-07-2024", 10400.0),
    ]
    mark_duplicates(records)
    assert duplicate_count(records) == 0
