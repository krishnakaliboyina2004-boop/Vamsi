"""
Automation controller for the authorised, post-authentication portion of
the workflow (spec sections 5, 6, 14, 19).

Hard boundaries enforced by this module:
  * It only ever navigates to config.INCOME_TAX_PORTAL_URL -- never a
    mirror, proxy, or third-party page.
  * It never receives, stores, or transmits the user's password. Login is
    always performed by the human in the opened browser window.
  * It never attempts to detect, solve, or click through CAPTCHA/OTP/MFA.
    Whenever the controller cannot confirm it has reached the expected
    post-login page within a short polling window, it stops and returns a
    HUMAN_ACTION_REQUIRED status instead of guessing or retrying blindly.
  * Portal DOM selectors are optional and operator-supplied via
    config.PORTAL_SELECTORS. If they are unset, the controller only opens
    the portal and lets the human complete every remaining step manually --
    it does not fall back to guessed selectors.

This module requires Playwright (`pip install playwright && playwright
install chromium`) and is best-effort scaffolding: the live portal's DOM
was not available to verify against while writing this, so selectors MUST
be confirmed by an operator against the real portal before relying on the
"assisted navigation" path in production (spec section 21).
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from enum import Enum
from typing import Optional

import config


class AutomationStatus(str, Enum):
    PORTAL_OPENED = "portal_opened"
    HUMAN_ACTION_REQUIRED = "human_action_required"
    NAVIGATED = "navigated"
    DOWNLOAD_READY = "download_ready"
    DOWNLOAD_FAILED = "download_failed"
    PORTAL_UNAVAILABLE = "portal_unavailable"
    SESSION_EXPIRED = "session_expired"


@dataclass
class AutomationResult:
    status: AutomationStatus
    message: str
    download_path: Optional[str] = None


class PortalAutomationController:
    """
    Thin, explicit wrapper around a Playwright browser context. Kept
    separate from Flask request handling so it can be swapped or stubbed
    (e.g. in tests) without touching the web layer.
    """

    def __init__(self, headless: bool = False):
        self.headless = headless
        self._browser = None
        self._context = None
        self._page = None

    def open_portal(self) -> AutomationResult:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            return AutomationResult(
                AutomationStatus.PORTAL_UNAVAILABLE,
                "Playwright is not installed. Run: pip install playwright && "
                "playwright install chromium",
            )

        try:
            self._playwright = sync_playwright().start()
            self._browser = self._playwright.chromium.launch(headless=self.headless)
            self._context = self._browser.new_context()
            self._page = self._context.new_page()
            self._page.goto(config.INCOME_TAX_PORTAL_URL, wait_until="domcontentloaded", timeout=30000)
        except Exception as exc:  # noqa: BLE001 - surfaced to the user, not swallowed
            return AutomationResult(
                AutomationStatus.PORTAL_UNAVAILABLE,
                f"The Income Tax e-Filing portal is currently unavailable or unreachable. "
                f"Please try again later. ({exc})",
            )

        return AutomationResult(
            AutomationStatus.PORTAL_OPENED,
            "Official Income Tax portal opened. Please complete login, including any "
            "CAPTCHA/OTP/MFA challenge, directly in the browser window.",
        )

    def wait_for_manual_login(self, poll_seconds: int = 5, max_wait_seconds: int = 600) -> AutomationResult:
        """
        Polls only for a coarse signal (URL change away from the login page)
        that the human has finished authenticating. Never inspects or
        interacts with CAPTCHA/OTP form fields.
        """
        if self._page is None:
            return AutomationResult(AutomationStatus.PORTAL_UNAVAILABLE, "Portal was not opened.")

        elapsed = 0
        login_url_fragment = "login"
        while elapsed < max_wait_seconds:
            try:
                current_url = self._page.url
            except Exception:
                return AutomationResult(
                    AutomationStatus.SESSION_EXPIRED,
                    "Your Income Tax portal session has expired. Please log in again.",
                )
            if login_url_fragment not in current_url.lower():
                return AutomationResult(AutomationStatus.NAVIGATED, "Login detected as complete.")
            time.sleep(poll_seconds)
            elapsed += poll_seconds

        return AutomationResult(
            AutomationStatus.HUMAN_ACTION_REQUIRED,
            "Manual verification required. Complete the verification on the official "
            "Income Tax portal, then click Continue.",
        )

    def navigate_to_payment_history(self) -> AutomationResult:
        """
        Assisted navigation via e-File -> e-Pay Tax -> Payment History.
        Only attempted if all required selectors are configured; otherwise
        the human is asked to navigate manually rather than guessing DOM
        structure.
        """
        selectors = config.PORTAL_SELECTORS
        required = ["efile_menu", "epay_tax_menu", "payment_history_menu"]
        if not all(selectors.get(k) for k in required):
            return AutomationResult(
                AutomationStatus.HUMAN_ACTION_REQUIRED,
                "Assisted navigation is not configured for this portal version. "
                "Please navigate manually: e-File -> e-Pay Tax -> Payment History, "
                "then click Continue.",
            )

        try:
            self._page.click(selectors["efile_menu"], timeout=10000)
            self._page.click(selectors["epay_tax_menu"], timeout=10000)
            self._page.click(selectors["payment_history_menu"], timeout=10000)
        except Exception as exc:  # noqa: BLE001
            return AutomationResult(
                AutomationStatus.HUMAN_ACTION_REQUIRED,
                f"Automated navigation failed ({exc}). Please navigate manually: "
                "e-File -> e-Pay Tax -> Payment History, then click Continue.",
            )

        return AutomationResult(AutomationStatus.NAVIGATED, "Reached Payment History.")

    def download_csi_for_range(self, from_date: str, to_date: str, download_dir: str) -> AutomationResult:
        selectors = config.PORTAL_SELECTORS
        required = ["payment_from_date_input", "payment_to_date_input", "download_csi_button"]
        if not all(selectors.get(k) for k in required):
            return AutomationResult(
                AutomationStatus.HUMAN_ACTION_REQUIRED,
                f"Please apply the payment date filter ({from_date} to {to_date}) and "
                "download the CSI file manually, then click Continue.",
            )

        try:
            self._page.fill(selectors["payment_from_date_input"], from_date)
            self._page.fill(selectors["payment_to_date_input"], to_date)
            with self._page.expect_download(timeout=60000) as download_info:
                self._page.click(selectors["download_csi_button"], timeout=10000)
            download = download_info.value
            dest_path = f"{download_dir}/{download.suggested_filename}"
            download.save_as(dest_path)
        except Exception as exc:  # noqa: BLE001
            return AutomationResult(
                AutomationStatus.DOWNLOAD_FAILED,
                f"CSI download failed for {from_date} to {to_date}. "
                f"Please verify the portal session and retry. ({exc})",
            )

        return AutomationResult(AutomationStatus.DOWNLOAD_READY, "CSI downloaded.", download_path=dest_path)

    def close(self) -> None:
        for obj in (self._context, self._browser):
            try:
                if obj:
                    obj.close()
            except Exception:
                pass
        try:
            if getattr(self, "_playwright", None):
                self._playwright.stop()
        except Exception:
            pass
