"""
TDS/Challan CSI file extractor.

IMPORTANT: The Income Tax Department has not published a single frozen
public schema for the CSI (Challan Status Inquiry) text file, and its exact
column layout/delimiter can vary by portal release. This module is
deliberately written to be delimiter-tolerant and column-mapping-driven
(spec section 21: "must not assume the current HTML/file structure will
remain unchanged... use configurable selectors"), rather than hard-coding a
fixed byte/column layout.

Before production use: obtain a handful of real, redacted CSI samples from
the portal and confirm/adjust COLUMN_ALIASES and DELIMITER_CANDIDATES below.

Contract:
    extract_challans(csi_file_path) -> ExtractionResult

The original CSI file is opened read-only and is never modified.
"""
from __future__ import annotations

import csv
import hashlib
import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

DELIMITER_CANDIDATES = ["^", "|", "\t", ","]

# Canonical field -> accepted header spellings seen across CSI/portal export
# variants. Extend this list rather than special-casing new files elsewhere.
COLUMN_ALIASES: dict[str, list[str]] = {
    "tan": ["tan", "deductor tan", "tan of deductor"],
    "bsr_code": ["bsr code", "bsr", "bank branch code"],
    "challan_serial_no": ["challan serial no", "challan serial number", "challan sr no", "csn"],
    "challan_no": ["challan no", "challan number"],
    "date_of_payment": ["date of payment", "date of deposit", "tender date", "payment date"],
    "tax_amount": ["tax amount", "basic tax", "income tax"],
    "surcharge": ["surcharge"],
    "cess": ["education cess", "cess", "health and education cess"],
    "interest": ["interest"],
    "penalty": ["penalty", "fee", "late filing fee", "fee u/s 234e"],
    "total_amount": ["total amount", "total", "total tax deposited"],
    "major_head": ["major head", "major head code"],
    "minor_head": ["minor head", "minor head code"],
    "assessment_year": ["assessment year", "ay", "tax year"],
    "challan_status": ["status", "challan status"],
}

REQUIRED_FOR_VALID_RECORD = ["bsr_code", "challan_serial_no", "date_of_payment"]


@dataclass
class ChallanRecord:
    tan: Optional[str] = None
    bsr_code: Optional[str] = None
    challan_serial_no: Optional[str] = None
    challan_no: Optional[str] = None
    date_of_payment: Optional[str] = None
    tax_amount: Optional[float] = None
    surcharge: Optional[float] = None
    cess: Optional[float] = None
    interest: Optional[float] = None
    penalty: Optional[float] = None
    total_amount: Optional[float] = None
    major_head: Optional[str] = None
    minor_head: Optional[str] = None
    assessment_year: Optional[str] = None
    applicable_act: Optional[str] = None
    challan_status: Optional[str] = None
    source_csi_file: Optional[str] = None
    source_date_range: Optional[str] = None
    is_duplicate_candidate: bool = False
    row_number: Optional[int] = None


@dataclass
class ExtractionResult:
    file_path: str
    file_hash: Optional[str] = None
    records: list[ChallanRecord] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    is_valid_file: bool = False


class CSIValidationError(Exception):
    pass


def _file_hash(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _sniff_delimiter(sample_lines: list[str]) -> str:
    best_delim, best_score = DELIMITER_CANDIDATES[0], -1
    for delim in DELIMITER_CANDIDATES:
        counts = [line.count(delim) for line in sample_lines if line.strip()]
        if not counts:
            continue
        # a good delimiter appears a consistent, non-zero number of times per line
        score = min(counts) if min(counts) > 0 else -1
        if score > best_score:
            best_score = score
            best_delim = delim
    return best_delim


def _normalize_header(cell: str) -> str:
    return cell.strip().lower().strip('"')


def _map_headers(header_row: list[str]) -> dict[int, str]:
    mapping: dict[int, str] = {}
    for idx, raw in enumerate(header_row):
        norm = _normalize_header(raw)
        for canonical, aliases in COLUMN_ALIASES.items():
            if norm in aliases:
                mapping[idx] = canonical
                break
    return mapping


def _to_float(value: str) -> Optional[float]:
    value = value.strip().replace(",", "")
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def determine_applicable_act(assessment_year_or_tax_year: Optional[str]) -> Optional[str]:
    """
    Per spec section 13: never infer the Act from the current calendar
    year. This helper only maps an explicit AY/Tax Year string already
    present in the CSI/portal data (or confirmed by the user) to the
    correct statute.
    """
    if not assessment_year_or_tax_year:
        return None
    value = assessment_year_or_tax_year.strip()
    # AY strings look like "2025-26"; Tax Year strings are represented the
    # same way but refer to the new Act from 2026-27 onwards.
    from config import LAST_AY_UNDER_1961

    try:
        start_year = int(value.split("-")[0])
        last_year = int(LAST_AY_UNDER_1961.split("-")[0])
    except (ValueError, IndexError):
        return None

    return "Income-tax Act, 1961" if start_year <= last_year else "Income-tax Act, 2025"


def extract_challans(
    csi_file_path: str,
    source_date_range: Optional[str] = None,
) -> ExtractionResult:
    """
    Parse a CSI file into structured ChallanRecord objects.

    Does not modify csi_file_path. Never fabricates a value for a field that
    is absent from the source file -- absent fields stay None and any record
    missing a required identifying field is reported as an exception rather
    than silently included.
    """
    result = ExtractionResult(file_path=csi_file_path)

    if not os.path.isfile(csi_file_path) or os.path.getsize(csi_file_path) == 0:
        result.errors.append("File does not exist or is empty.")
        return result

    result.file_hash = _file_hash(csi_file_path)

    try:
        with open(csi_file_path, "r", encoding="utf-8-sig", errors="replace") as fh:
            lines = [line.rstrip("\n").rstrip("\r") for line in fh.readlines()]
    except OSError as exc:
        result.errors.append(f"Could not read file: {exc}")
        return result

    non_empty = [line for line in lines if line.strip()]
    if not non_empty:
        result.errors.append("File contains no data rows.")
        return result

    delimiter = _sniff_delimiter(non_empty[:20])
    reader = list(csv.reader(non_empty, delimiter=delimiter))

    header_idx = 0
    header_mapping = _map_headers(reader[header_idx])
    data_rows = reader[header_idx + 1:]

    if not header_mapping:
        result.errors.append(
            "Could not recognise CSI column headers. The portal export format "
            "may have changed; update modules/csi_extractor.py COLUMN_ALIASES."
        )
        return result

    for row_number, row in enumerate(data_rows, start=header_idx + 2):
        if not any(cell.strip() for cell in row):
            continue
        values: dict[str, str] = {}
        for idx, canonical in header_mapping.items():
            if idx < len(row):
                values[canonical] = row[idx].strip()

        missing_required = [f for f in REQUIRED_FOR_VALID_RECORD if not values.get(f)]
        if missing_required:
            result.errors.append(
                f"Row {row_number}: missing required field(s) {missing_required}; skipped."
            )
            continue

        ay = values.get("assessment_year")
        record = ChallanRecord(
            tan=values.get("tan") or None,
            bsr_code=values.get("bsr_code") or None,
            challan_serial_no=values.get("challan_serial_no") or None,
            challan_no=values.get("challan_no") or None,
            date_of_payment=values.get("date_of_payment") or None,
            tax_amount=_to_float(values.get("tax_amount", "")),
            surcharge=_to_float(values.get("surcharge", "")),
            cess=_to_float(values.get("cess", "")),
            interest=_to_float(values.get("interest", "")),
            penalty=_to_float(values.get("penalty", "")),
            total_amount=_to_float(values.get("total_amount", "")),
            major_head=values.get("major_head") or None,
            minor_head=values.get("minor_head") or None,
            assessment_year=ay or None,
            applicable_act=determine_applicable_act(ay),
            challan_status=values.get("challan_status") or None,
            source_csi_file=os.path.basename(csi_file_path),
            source_date_range=source_date_range,
            row_number=row_number,
        )
        result.records.append(record)

    result.is_valid_file = len(result.records) > 0 or len(result.errors) == 0
    return result
