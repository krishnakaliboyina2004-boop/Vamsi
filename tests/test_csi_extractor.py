import os

from modules.csi_extractor import determine_applicable_act, extract_challans

SAMPLE_CSI = (
    "TAN^BSR Code^Challan Serial No^Date of Payment^Tax Amount^Surcharge^Cess^"
    "Interest^Penalty^Total Amount^Major Head^Minor Head^Assessment Year^Status\n"
    "ABCD12345E^0510001^000123^15-07-2024^10000^0^400^0^0^10400^0021^200^2025-26^Booked\n"
    "ABCD12345E^0510001^000124^20-08-2024^5000^0^200^0^0^5200^0021^200^2027-28^Booked\n"
    # missing required BSR code -> should be reported as an exception, not fabricated
    "ABCD12345E^^000125^25-09-2024^1000^0^40^0^0^1040^0021^200^2025-26^Booked\n"
)


def _write_sample(tmp_path):
    path = tmp_path / "sample.csi"
    path.write_text(SAMPLE_CSI, encoding="utf-8")
    return str(path)


def test_extract_challans_parses_valid_rows(tmp_path):
    path = _write_sample(tmp_path)
    result = extract_challans(path, source_date_range="2024-04-01 to 2025-03-31")

    assert result.is_valid_file
    assert len(result.records) == 2
    first = result.records[0]
    assert first.tan == "ABCD12345E"
    assert first.bsr_code == "0510001"
    assert first.total_amount == 10400.0
    assert first.source_date_range == "2024-04-01 to 2025-03-31"


def test_extract_challans_reports_missing_required_field_as_error_not_fabrication(tmp_path):
    path = _write_sample(tmp_path)
    result = extract_challans(path)

    assert any("missing required field" in e for e in result.errors)
    assert len(result.records) == 2  # the incomplete row was excluded, not guessed


def test_extract_challans_does_not_mutate_original_file(tmp_path):
    path = _write_sample(tmp_path)
    original = open(path, "rb").read()
    extract_challans(path)
    assert open(path, "rb").read() == original


def test_extract_challans_missing_file_reports_error(tmp_path):
    result = extract_challans(str(tmp_path / "missing.csi"))
    assert not result.is_valid_file
    assert result.errors


def test_determine_applicable_act_uses_ay_boundary_not_calendar_year():
    assert determine_applicable_act("2025-26") == "Income-tax Act, 1961"
    assert determine_applicable_act("2026-27") == "Income-tax Act, 1961"
    assert determine_applicable_act("2027-28") == "Income-tax Act, 2025"
    assert determine_applicable_act(None) is None
