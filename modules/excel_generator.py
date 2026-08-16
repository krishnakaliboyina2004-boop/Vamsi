"""
Excel workbook generation (spec section 11).

Builds a 3-sheet workbook: Challan Details, Summary, Exceptions.
Never invents a field value the source CSI data did not provide -- absent
fields are written as blank cells, not fabricated placeholders.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from modules.csi_extractor import ChallanRecord

CHALLAN_COLUMNS = [
    ("tan", "TAN"),
    ("bsr_code", "BSR Code"),
    ("challan_serial_no", "Challan Serial Number"),
    ("challan_no", "Challan Number"),
    ("date_of_payment", "Date of Payment"),
    ("tax_amount", "Tax Amount"),
    ("surcharge", "Surcharge"),
    ("cess", "Education Cess / Applicable Component"),
    ("interest", "Interest"),
    ("penalty", "Penalty / Fee"),
    ("total_amount", "Total Amount"),
    ("major_head", "Major Head"),
    ("minor_head", "Minor Head"),
    ("assessment_year", "Assessment Year / Tax Year"),
    ("applicable_act", "Applicable Act"),
    ("challan_status", "Challan Status"),
    ("source_csi_file", "Source CSI File"),
    ("source_date_range", "Source Date Range"),
]


@dataclass
class ProcessingSummary:
    csi_files_processed: int = 0
    csi_files_failed: int = 0
    challans_extracted: int = 0
    total_challan_amount: float = 0.0
    date_range_processed: str = ""
    act_1961_records: int = 0
    act_2025_records: int = 0
    duplicate_records: int = 0
    processing_timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class ExceptionEntry:
    category: str  # e.g. "Failed CSI file", "Invalid file", "Duplicate challan", "Parsing error", "Missing field", "Portal download failure"
    detail: str
    source: str = ""


def _autosize(ws):
    for col_cells in ws.columns:
        length = max((len(str(c.value)) if c.value is not None else 0) for c in col_cells)
        col_letter = get_column_letter(col_cells[0].column)
        ws.column_dimensions[col_letter].width = min(max(length + 2, 10), 45)


def generate_workbook(
    records: list[ChallanRecord],
    summary: ProcessingSummary,
    exceptions: list[ExceptionEntry],
    output_path: str,
) -> str:
    wb = Workbook()

    ws1 = wb.active
    ws1.title = "Challan Details"
    header_font = Font(bold=True)
    ws1.append([label for _, label in CHALLAN_COLUMNS] + ["Duplicate Candidate"])
    for cell in ws1[1]:
        cell.font = header_font
    for record in records:
        row = [getattr(record, key) for key, _ in CHALLAN_COLUMNS]
        row.append("Yes" if record.is_duplicate_candidate else "No")
        ws1.append(row)
    _autosize(ws1)

    ws2 = wb.create_sheet("Summary")
    summary_rows = [
        ("Number of CSI files processed", summary.csi_files_processed),
        ("Number of CSI files failed", summary.csi_files_failed),
        ("Number of challans extracted", summary.challans_extracted),
        ("Total challan amount", round(summary.total_challan_amount, 2)),
        ("Date range processed", summary.date_range_processed),
        ("Income-tax Act 1961 records", summary.act_1961_records),
        ("Income-tax Act 2025 records", summary.act_2025_records),
        ("Duplicate records", summary.duplicate_records),
        ("Processing timestamp", summary.processing_timestamp),
    ]
    ws2.append(["Metric", "Value"])
    for cell in ws2[1]:
        cell.font = header_font
    for label, value in summary_rows:
        ws2.append([label, value])
    _autosize(ws2)

    ws3 = wb.create_sheet("Exceptions")
    ws3.append(["Category", "Detail", "Source"])
    for cell in ws3[1]:
        cell.font = header_font
    for exc in exceptions:
        ws3.append([exc.category, exc.detail, exc.source])
    _autosize(ws3)

    wb.save(output_path)
    return output_path


def build_summary(
    records: list[ChallanRecord],
    csi_files_processed: int,
    csi_files_failed: int,
    date_range_processed: str,
) -> ProcessingSummary:
    total_amount = sum(r.total_amount for r in records if r.total_amount is not None)
    act_1961 = sum(1 for r in records if r.applicable_act == "Income-tax Act, 1961")
    act_2025 = sum(1 for r in records if r.applicable_act == "Income-tax Act, 2025")
    duplicates = sum(1 for r in records if r.is_duplicate_candidate)
    return ProcessingSummary(
        csi_files_processed=csi_files_processed,
        csi_files_failed=csi_files_failed,
        challans_extracted=len(records),
        total_challan_amount=total_amount,
        date_range_processed=date_range_processed,
        act_1961_records=act_1961,
        act_2025_records=act_2025,
        duplicate_records=duplicates,
    )
