"""
Non-sensitive audit trail (spec section 16).

Never receives or writes: password, OTP, MFA code, auth token, session
cookie, or any full credential. Callers must not pass those values in.
"""
from __future__ import annotations

import json
import os
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

import config

_FORBIDDEN_KEYS = {"password", "otp", "mfa_code", "auth_token", "session_cookie", "credential"}


@dataclass
class AuditEntry:
    processing_id: str
    user_session_id: str
    start_timestamp: str
    end_timestamp: str = ""
    requested_date_range: str = ""
    csi_date_ranges: list = field(default_factory=list)
    files_downloaded: int = 0
    files_processed_successfully: int = 0
    challans_extracted: int = 0
    duplicates: int = 0
    exceptions: int = 0
    output_file_name: str = ""
    processing_status: str = "in_progress"


def new_processing_id() -> str:
    return f"proc_{uuid.uuid4().hex[:16]}"


def start_entry(user_session_id: str, requested_date_range: str) -> AuditEntry:
    return AuditEntry(
        processing_id=new_processing_id(),
        user_session_id=user_session_id,
        start_timestamp=datetime.now(timezone.utc).isoformat(),
        requested_date_range=requested_date_range,
    )


def _scrub(d: dict) -> dict:
    return {k: v for k, v in d.items() if k.lower() not in _FORBIDDEN_KEYS}


def write_entry(entry: AuditEntry) -> str:
    entry.end_timestamp = entry.end_timestamp or datetime.now(timezone.utc).isoformat()
    payload = _scrub(asdict(entry))
    path = os.path.join(config.AUDIT_LOG_DIR, f"{entry.processing_id}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    return path
