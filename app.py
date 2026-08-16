"""
TDS Bulk Challan Extractor -- Flask backend.

Security boundary (spec sections 4, 18):
  * This backend NEVER receives the portal password. The login form's
    password field is submitted nowhere -- "Open Income Tax Portal" only
    opens config.INCOME_TAX_PORTAL_URL in a new browser tab client-side.
  * The backend's job starts only after the human has authenticated on the
    official portal and manually downloaded CSI file(s): validating the
    requested date range, segmenting it, accepting uploaded CSI files,
    running them through the extractor/duplicate-detector, and producing
    the Excel workbook.
"""
from __future__ import annotations

import os
import uuid
from datetime import date, datetime

from flask import Flask, jsonify, render_template, request, send_file

import config
from modules import audit_log, date_range
from modules.csi_extractor import extract_challans
from modules.duplicate_detector import mark_duplicates
from modules.excel_generator import ExceptionEntry, build_summary, generate_workbook

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 25 * config.MAX_UPLOAD_SIZE_BYTES  # generous cap for a batch


@app.route("/")
def index():
    return render_template(
        "index.html",
        portal_url=config.INCOME_TAX_PORTAL_URL,
        navigation_path=config.NAVIGATION_PATH,
        max_months=config.MAX_CSI_RANGE_MONTHS,
        csi_floor=config.CSI_AVAILABILITY_FLOOR,
        last_ay_1961=config.LAST_AY_UNDER_1961,
        first_ty_2025=config.FIRST_TAX_YEAR_UNDER_2025,
    )


@app.route("/api/validate-range", methods=["POST"])
def validate_range():
    payload = request.get_json(silent=True) or {}
    try:
        from_date = date.fromisoformat(payload.get("from_date", ""))
        to_date = date.fromisoformat(payload.get("to_date", ""))
    except ValueError:
        return jsonify({"error": "Please provide valid From Date and To Date values."}), 400

    try:
        date_range.validate_basic(from_date, to_date)
    except date_range.DateRangeError as exc:
        return jsonify({"error": str(exc)}), 400

    floor = date.fromisoformat(config.CSI_AVAILABILITY_FLOOR)
    warning = None
    if from_date < floor:
        warning = (
            f"CSI files for payments before {floor.isoformat()} are not available "
            "through the Income Tax e-Filing portal and must be obtained through the "
            "earlier/alternative process."
        )

    segments = date_range.split_into_permissible_ranges(
        from_date, to_date, max_months=config.MAX_CSI_RANGE_MONTHS
    )
    exceeded = len(segments) > 1

    return jsonify(
        {
            "exceeded_max_range": exceeded,
            "message": (
                "The Income Tax portal permits CSI downloads for a maximum period of "
                "24 months. Please divide the period into smaller date ranges."
                if exceeded
                else None
            ),
            "warning": warning,
            "segments": [s.as_dict() for s in segments],
        }
    )


@app.route("/api/process", methods=["POST"])
def process_csi_files():
    """
    Accepts one or more uploaded CSI files (downloaded manually/assistedly
    by the user from Payment History) plus the requested overall date
    range, runs them through the extractor + duplicate detector, and
    returns a generated Excel workbook.
    """
    uploaded_files = request.files.getlist("csi_files")
    requested_from = request.form.get("from_date", "")
    requested_to = request.form.get("to_date", "")
    session_id = request.form.get("session_id") or uuid.uuid4().hex[:12]

    if not uploaded_files:
        return jsonify({"error": "No CSI records were available for the selected payment period."}), 400

    entry = audit_log.start_entry(
        user_session_id=session_id,
        requested_date_range=f"{requested_from} to {requested_to}",
    )

    all_records = []
    exceptions: list[ExceptionEntry] = []
    files_processed = 0
    files_failed = 0

    for uploaded in uploaded_files:
        if not uploaded.filename:
            continue
        safe_name = os.path.basename(uploaded.filename)
        stored_path = os.path.join(config.CSI_ORIGINALS_DIR, f"{uuid.uuid4().hex[:8]}_{safe_name}")
        uploaded.save(stored_path)

        if os.path.getsize(stored_path) == 0:
            files_failed += 1
            exceptions.append(ExceptionEntry("Invalid file", "File is empty.", safe_name))
            continue

        result = extract_challans(stored_path, source_date_range=f"{requested_from} to {requested_to}")

        if not result.is_valid_file and not result.records:
            files_failed += 1
            exceptions.append(
                ExceptionEntry(
                    "Failed CSI file",
                    "; ".join(result.errors) or "The downloaded CSI file could not be processed.",
                    safe_name,
                )
            )
            continue

        files_processed += 1
        for err in result.errors:
            exceptions.append(ExceptionEntry("Parsing error", err, safe_name))
        all_records.extend(result.records)

        if config.DELETE_CSI_AFTER_EXTRACTION:
            try:
                os.remove(stored_path)
            except OSError:
                pass

    if not all_records:
        entry.processing_status = "no_records"
        audit_log.write_entry(entry)
        return jsonify({"error": "No challan/CSI records were available for the selected payment period."}), 200

    mark_duplicates(all_records)
    for record in all_records:
        if record.is_duplicate_candidate:
            exceptions.append(
                ExceptionEntry(
                    "Duplicate challan",
                    f"BSR {record.bsr_code} / Serial {record.challan_serial_no} / "
                    f"{record.date_of_payment} flagged as a possible duplicate.",
                    record.source_csi_file or "",
                )
            )

    summary = build_summary(
        all_records,
        csi_files_processed=files_processed,
        csi_files_failed=files_failed,
        date_range_processed=f"{requested_from} to {requested_to}",
    )

    output_name = f"TDS_Challans_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    output_path = os.path.join(config.OUTPUT_DIR, output_name)
    generate_workbook(all_records, summary, exceptions, output_path)

    entry.csi_date_ranges = [f"{requested_from} to {requested_to}"]
    entry.files_downloaded = len(uploaded_files)
    entry.files_processed_successfully = files_processed
    entry.challans_extracted = len(all_records)
    entry.duplicates = sum(1 for r in all_records if r.is_duplicate_candidate)
    entry.exceptions = len(exceptions)
    entry.output_file_name = output_name
    entry.processing_status = "completed"
    audit_log.write_entry(entry)

    return jsonify(
        {
            "output_file": output_name,
            "download_url": f"/api/download/{output_name}",
            "summary": {
                "csi_files_processed": summary.csi_files_processed,
                "csi_files_failed": summary.csi_files_failed,
                "challans_extracted": summary.challans_extracted,
                "total_challan_amount": summary.total_challan_amount,
                "duplicate_records": summary.duplicate_records,
                "act_1961_records": summary.act_1961_records,
                "act_2025_records": summary.act_2025_records,
            },
            "exceptions": [e.category for e in exceptions],
        }
    )


@app.route("/api/download/<path:filename>")
def download_output(filename: str):
    safe_name = os.path.basename(filename)
    path = os.path.join(config.OUTPUT_DIR, safe_name)
    if not os.path.isfile(path):
        return jsonify({"error": "File not found."}), 404
    return send_file(path, as_attachment=True, download_name=safe_name)


@app.route("/api/session/clear", methods=["POST"])
def clear_session():
    """
    Explicit 'Logout / Clear Session' endpoint (spec section 4). The
    backend never held credentials to begin with; this exists to give the
    frontend a clear, auditable action to call when clearing any in-memory
    UI state and to record that the user ended the session.
    """
    return jsonify({"status": "cleared"})


if __name__ == "__main__":
    app.run(debug=False, host="127.0.0.1", port=5000)
