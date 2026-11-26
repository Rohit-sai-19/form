
import logging
import multiprocessing
import queue
import time
from uuid import uuid4

import json
from pathlib import Path

from playwright.sync_api import (
    sync_playwright,
    Error as PlaywrightError,
)

from app.services.form_autofill import _fill_detected_form
from app.services.form_detection import (
    validate_public_url,
    FormDetectionError,
    UnsafeURLError,
)

logger = logging.getLogger(__name__)

# Active browser processes in this backend instance.
_sessions = {}


def _visible_local_browser_worker(
    html_content,
    form_index,
    original_form,
    approved_fields,
    result_queue,
):
    """Open the fixed local test fixture in a visible browser."""

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=False)

            try:
                context = browser.new_context(
                    accept_downloads=False
                )

                try:
                    page = context.new_page()
                    page.set_default_timeout(10000)

                    # Block every network request in this local test.
                    page.route(
                        "**/*",
                        lambda route: route.abort()
                    )

                    page.set_content(
                        html_content,
                        wait_until="domcontentloaded",
                    )

                    # Prevent accidental form submission.
                    page.evaluate("""
                        () => {
                            document.addEventListener(
                                "submit",
                                (event) => {
                                    event.preventDefault();
                                    event.stopImmediatePropagation();
                                },
                                true
                            );

                            document.querySelectorAll(
                                'button[type="submit"], input[type="submit"]'
                            ).forEach((button) => {
                                button.disabled = true;
                            });
                        }
                    """)

                    report = _fill_detected_form(
                        page,
                        form_index,
                        original_form,
                        approved_fields,
                    )

                    result_queue.put({
                        "success": True,
                        "report": report,
                    })

                    # Keep the browser visible for inspection.
                    while not page.is_closed():
                        time.sleep(0.5)

                finally:
                    context.close()

            finally:
                browser.close()

    except Exception as exc:
        logger.exception("Local visible browser session failed")

        try:
            result_queue.put({
                "success": False,
                "error": (
                    f"{type(exc).__name__}: {str(exc)[:300]}"
                ),
            })
        except Exception:
            pass

def start_local_browser_session(
    form_index: int,
    approved_fields: list[dict],
) -> dict:
    """Start a visible browser using only the fixed local fixture."""

    if not approved_fields:
        raise FormDetectionError(
            "No approved fields were provided."
        )

    backend_dir = Path(__file__).resolve().parents[2]

    html_path = (
        backend_dir
        / "test_forms"
        / "startup_funding_application.html"
    )

    json_path = (
        backend_dir
        / "test_forms"
        / "detected_form.json"
    )

    if not html_path.is_file() or not json_path.is_file():
        raise FormDetectionError(
            "Local test fixture or detected-form JSON was not found."
        )

    html_content = html_path.read_text(encoding="utf-8")

    detected_data = json.loads(
        json_path.read_text(encoding="utf-8")
    )

    forms = detected_data.get("forms", [])

    if form_index < 0 or form_index >= len(forms):
        raise FormDetectionError(
            "Invalid local fixture form index."
        )

    original_form = forms[form_index]

    session_id = str(uuid4())

    context = multiprocessing.get_context("spawn")
    result_queue = context.Queue()

    process = context.Process(
        target=_visible_local_browser_worker,
        args=(
            html_content,
            form_index,
            original_form,
            approved_fields,
            result_queue,
        ),
        daemon=True,
    )

    process.start()

    try:
        result = result_queue.get(timeout=60)

    except queue.Empty:
        process.terminate()
        process.join(timeout=5)

        raise FormDetectionError(
            "Local browser session did not start within 60 seconds."
        )

    if not result.get("success"):
        process.join(timeout=5)

        raise FormDetectionError(
            result.get("error", "Local browser session failed.")
        )

    _sessions[session_id] = {
        "process": process,
        "result_queue": result_queue,
    }

    return {
        "success": True,
        "session_id": session_id,
        "report": result["report"],
        "browser_open": True,
        "message": (
            "Local test fields filled. Inspect the visible browser. "
            "Network requests and form submission are blocked."
        ),
    }

def _visible_browser_worker(
    url,
    form_index,
    original_form,
    approved_fields,
    result_queue,
):
    """Run a visible browser in a separate process."""

    try:
        validate_public_url(url)

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=False)

            try:
                context = browser.new_context(
                    accept_downloads=False
                )

                try:
                    page = context.new_page()
                    page.set_default_navigation_timeout(20000)
                    page.set_default_timeout(10000)

                    def protect_request(route):
                        try:
                            request = route.request

                            # Allow only read-only HTTP methods.
                            if request.method.upper() not in ("GET", "HEAD", "OPTIONS"):
                                route.abort()
                                return

                            # Validate every requested URL.
                            validate_public_url(request.url)

                            route.continue_()

                        except Exception:
                            route.abort()

                    page.route("**/*", protect_request)
                    response = page.goto(
                        url,
                        wait_until="domcontentloaded",
                        timeout=20000,
                    )

                    if response and response.status >= 400:
                        raise FormDetectionError(
                            f"Webpage returned HTTP {response.status}."
                        )

                    validate_public_url(page.url)
                    # Prevent accidental form submission.
                    page.evaluate("""
                        () => {
                            document.addEventListener(
                                "submit",
                                (event) => {
                                    event.preventDefault();
                                    event.stopImmediatePropagation();
                                },
                                true
                            );

                            document.querySelectorAll(
                                'button[type="submit"], input[type="submit"]'
                            ).forEach((button) => {
                                button.disabled = true;
                            });
                        }
                    """)
                    report = _fill_detected_form(
                        page,
                        form_index,
                        original_form,
                        approved_fields,
                    )

                    result_queue.put({
                        "success": True,
                        "report": report,
                    })

                    # Keep the visible browser open for inspection.
                    while not page.is_closed():
                        time.sleep(0.5)

                finally:
                    context.close()

            finally:
                browser.close()

    except Exception as exc:
        logger.exception("Visible browser session failed")

        try:
            result_queue.put({
                "success": False,
                "error": (
                    f"{type(exc).__name__}: {str(exc)[:300]}"
                ),
            })
        except Exception:
            pass


def start_browser_session(
    url: str,
    form_index: int,
    original_form: dict,
    approved_fields: list[dict],
) -> dict:
    """Start a visible browser and return its fill report."""

    validate_public_url(url)

    if not approved_fields:
        raise FormDetectionError(
            "No approved fields were provided."
        )

    session_id = str(uuid4())

    # Windows requires spawn for safe independent processes.
    context = multiprocessing.get_context("spawn")
    result_queue = context.Queue()

    process = context.Process(
        target=_visible_browser_worker,
        args=(
            url,
            form_index,
            original_form,
            approved_fields,
            result_queue,
        ),
        daemon=True,
    )

    process.start()

    try:
        result = result_queue.get(timeout=60)

    except queue.Empty:
        process.terminate()
        process.join(timeout=5)

        raise FormDetectionError(
            "Browser session did not finish opening within 60 seconds."
        )

    if not result.get("success"):
        process.join(timeout=5)

        raise FormDetectionError(
            result.get("error", "Browser session failed.")
        )

    _sessions[session_id] = {
        "process": process,
        "result_queue": result_queue,
    }

    return {
        "success": True,
        "session_id": session_id,
        "report": result["report"],
        "browser_open": True,
        "message": (
            "Approved fields filled. Review the visible browser. "
            "The application has not been submitted."
        ),
    }


def close_browser_session(session_id: str) -> dict:
    """Close a browser session started by this backend."""

    session = _sessions.pop(session_id, None)

    if not session:
        raise FormDetectionError(
            "Browser session was not found or is already closed."
        )

    process = session["process"]

    if process.is_alive():
        process.terminate()

    process.join(timeout=5)

    try:
        session["result_queue"].close()
    except Exception:
        pass

    return {
        "success": True,
        "session_id": session_id,
        "browser_open": False,
        "message": "Browser session closed.",
    }
