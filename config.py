"""
Central configuration for the TDS Bulk Challan Extractor.

Kept deliberately explicit and editable rather than hard-coded inline in
modules, per the requirement that portal selectors, segmentation limits and
retention policy must remain configurable (spec sections 17 and 21).
"""
import os

# --- Official portal -------------------------------------------------------
INCOME_TAX_PORTAL_URL = "https://www.incometax.gov.in/iec/foportal/"

# Human-readable navigation path the user is guided through after manual
# login. These are NOT relied upon for automated clicking against unknown/
# unverified DOM structure -- they are shown to the user, and only used as
# *optional* automation hints when explicitly enabled and verified by an
# operator against the live portal before production use.
NAVIGATION_PATH = ["e-File", "e-Pay Tax", "Payment History"]

# Optional CSS/XPath selectors for assisted navigation. Left blank by
# default -- the portal DOM is not something this codebase should assume is
# stable. Fill these in only after verifying them against the live portal,
# and keep them under version control review since they can silently break.
PORTAL_SELECTORS = {
    "efile_menu": os.environ.get("SEL_EFILE_MENU", ""),
    "epay_tax_menu": os.environ.get("SEL_EPAY_TAX_MENU", ""),
    "payment_history_menu": os.environ.get("SEL_PAYMENT_HISTORY_MENU", ""),
    "payment_from_date_input": os.environ.get("SEL_FROM_DATE", ""),
    "payment_to_date_input": os.environ.get("SEL_TO_DATE", ""),
    "download_csi_button": os.environ.get("SEL_DOWNLOAD_CSI", ""),
}

# --- CSI download rules -----------------------------------------------------
MAX_CSI_RANGE_MONTHS = 24
# CSI files are not available via the e-Filing portal for payments before
# this date (per current official FAQ guidance). Configurable because this
# is departmental policy, not a code constant that should be trusted blindly.
CSI_AVAILABILITY_FLOOR = "2022-07-01"

# --- Act transition rule -----------------------------------------------------
# AY 2026-27 or earlier -> Income-tax Act 1961.
# Tax Year 2026-27 onwards -> Income-tax Act 2025.
# This must never be inferred from "current calendar year" -- only from the
# assessment year / tax year the user selects or confirms.
LAST_AY_UNDER_1961 = "2026-27"
FIRST_TAX_YEAR_UNDER_2025 = "2026-27"

# --- File retention (privacy-by-design, spec section 17) -------------------
DELETE_CSI_AFTER_EXTRACTION = os.environ.get("DELETE_CSI_AFTER_EXTRACTION", "no").lower() == "yes"
RETENTION_PERIOD_DAYS = int(os.environ.get("RETENTION_PERIOD_DAYS", "30"))

# --- Storage paths (local only, never uploaded elsewhere) ------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
CSI_ORIGINALS_DIR = os.path.join(DATA_DIR, "csi_originals")
OUTPUT_DIR = os.path.join(DATA_DIR, "output")
AUDIT_LOG_DIR = os.path.join(DATA_DIR, "audit")

for _d in (CSI_ORIGINALS_DIR, OUTPUT_DIR, AUDIT_LOG_DIR):
    os.makedirs(_d, exist_ok=True)

MAX_UPLOAD_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB per CSI file
