import os

from openpyxl import load_workbook

from modules.csi_extractor import ChallanRecord
from modules.excel_generator import ExceptionEntry, build_summary, generate_workbook


def test_generate_workbook_creates_three_sheets(tmp_path):
    records = [
        ChallanRecord(
            tan="ABCD12345E",
            bsr_code="0510001",
            challan_serial_no="000123",
            date_of_payment="15-07-2024",
            total_amount=10400.0,
            assessment_year="2025-26",
            applicable_act="Income-tax Act, 1961",
        )
    ]
    summary = build_summary(records, csi_files_processed=1, csi_files_failed=0, date_range_processed="2024-04-01 to 2025-03-31")
    exceptions = [ExceptionEntry("Duplicate challan", "example", "sample.csi")]

    out_path = str(tmp_path / "out.xlsx")
    generate_workbook(records, summary, exceptions, out_path)

    assert os.path.isfile(out_path)
    wb = load_workbook(out_path)
    assert wb.sheetnames == ["Challan Details", "Summary", "Exceptions"]
    assert wb["Challan Details"].max_row == 2  # header + 1 record
    assert wb["Exceptions"].max_row == 2  # header + 1 exception
