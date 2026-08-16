# TDS Bulk Challan Extractor

A secure automation assistant that helps an authorised user retrieve TDS
payment CSI records from the official Income Tax e-Filing portal
(`https://www.incometax.gov.in/iec/foportal/`) and turn them into a
structured Excel workbook, without automating around any of the
Department's authentication or anti-bot controls.

## What this application does

1. Provides a UI to open the **official** Income Tax portal (never a
   mirror, proxy, or lookalike page).
2. Lets the human complete login, CAPTCHA, OTP and MFA entirely on that
   official page — this application never sees, stores, or transmits the
   password, and never attempts to solve or bypass any of those controls.
3. Once you've reached Payment History and confirmed the applicable Act
   (Income-tax Act 1961 vs 2025) and payment-date range, validates the
   range and — if it exceeds the portal's 24-month limit — splits it into
   valid sub-ranges you can apply one at a time.
4. Accepts the CSI file(s) you download manually (or via the optional
   assisted-navigation path — see below) and runs them through the
   Challan Extractor.
5. Flags likely duplicate challans (by BSR Code + Challan Serial Number +
   Date of Payment + Amount) without deleting anything.
6. Produces a 3-sheet Excel workbook: **Challan Details**, **Summary**,
   **Exceptions**.
7. Writes a non-sensitive audit log per processing run (never a password,
   OTP, MFA code, token, or session cookie).

## Security boundary

- The password field on the login screen is **never submitted to this
  application's backend**. "Open Income Tax Portal" only calls
  `window.open()` on the official portal URL in the browser.
- `modules/automation_controller.py` (Playwright-based, optional) only
  opens the official portal URL, polls for a coarse "login looks
  complete" signal, and otherwise defers every security-sensitive step to
  the human. It never inspects, fills, or bypasses CAPTCHA/OTP/MFA fields.
- Assisted navigation and CSI download selectors
  (`config.PORTAL_SELECTORS`) are blank by default. They are **not**
  guessed — an operator must supply and verify them against the live
  portal before the assisted path does anything beyond asking the human
  to act manually.
- Downloaded CSI files and generated Excel files stay local
  (`app/data/`) and are gitignored; they are never sent to a third-party
  API or AI model.

## Project layout

```
app.py                      Flask backend: date-range validation, CSI
                             upload -> extraction -> Excel pipeline
config.py                   Portal URL, selectors, date-range/retention
                             policy -- all deliberately editable, not
                             hard-coded inline in modules
modules/
  date_range.py              24-month segmentation logic
  csi_extractor.py           extract_challans(csi_file) -> records
  duplicate_detector.py      composite-key duplicate flagging
  excel_generator.py         3-sheet workbook generation
  audit_log.py                non-sensitive audit trail
  automation_controller.py   optional Playwright-based portal automation
templates/index.html        UI (login, verification, date range/Act,
                             upload, results, logout)
static/app.js, style.css
tests/                       pytest coverage for the modules above
```

## Running it

```bash
cd app
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py     # http://127.0.0.1:5000
```

Run tests:

```bash
source .venv/bin/activate
python -m pytest -q
```

The Playwright-based assisted navigation is optional. If you want to use
it, also run `playwright install chromium` and set the
`SEL_EFILE_MENU` / `SEL_EPAY_TAX_MENU` / `SEL_PAYMENT_HISTORY_MENU` /
`SEL_FROM_DATE` / `SEL_TO_DATE` / `SEL_DOWNLOAD_CSI` environment
variables to selectors you have verified against the live portal. Without
them, the app simply asks the human to complete each step manually.

## Known limitations / before production use

- **CSI file format**: the Income Tax Department has not published a
  single frozen schema for the CSI text export, and its layout can vary
  by portal release. `modules/csi_extractor.py` sniffs the delimiter and
  maps columns via `COLUMN_ALIASES` rather than assuming a fixed byte
  layout, but you should confirm/extend that mapping against a handful of
  real (redacted) CSI samples before relying on it for compliance work.
- **Portal DOM**: assisted-navigation selectors are unset by default for
  the same reason — verify them against the live portal before enabling.
- **Legal review**: the technical controls here (no credential storage,
  no third-party transmission, configurable retention, non-sensitive
  audit logging) support DPDP-style data-minimisation principles but are
  not themselves a compliance certification. Have a qualified professional
  review this deployment before production use.
- CSI files for payments before **1 July 2022** are not available via the
  e-Filing portal per current Department guidance; the app surfaces a
  warning rather than attempting to download them.
