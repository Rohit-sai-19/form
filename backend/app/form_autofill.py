
import json
import logging

from playwright.sync_api import (
    sync_playwright,
    Error as PlaywrightError,
)

from app.services.form_detection import (
    EXTRACTION_SCRIPT,
    validate_public_url,
    FormDetectionError,
    UnsafeURLError,
)

logger = logging.getLogger(__name__)


SUPPORTED_TYPES = {
    "text",
    "email",
    "tel",
    "url",
    "number",
    "textarea",
    "select",
    "radio",
    "radio_group",
}


def _attribute_selector(attribute: str, value: str) -> str:
    """Build a safely quoted CSS attribute selector."""
    return f'[{attribute}={json.dumps(value)}]'


def _fill_detected_form(
    page,
    form_index: int,
    original_form: dict,
    approved_fields: list[dict],
) -> dict:
    """Fill only approved fields whose identity still matches."""

    filled = []
    skipped = []

    forms = page.evaluate(EXTRACTION_SCRIPT)

    if form_index < 0 or form_index >= len(forms):
        raise FormDetectionError(
            "The selected form no longer exists."
        )

    live_form = forms[form_index]

    # Verify that the original form still identifies the same form.
    if (
        original_form.get("form_id")
        and original_form.get("form_id") != live_form.get("form_id")
    ):
        raise FormDetectionError(
            "The selected form has changed since detection."
        )

    original_fields = original_form.get("fields", [])
    live_fields = live_form.get("fields", [])

    if len(original_fields) != len(live_fields):
        raise FormDetectionError(
            "The form fields have changed since detection. "
            "Run form detection again."
        )

    form_locator = page.locator("form").nth(form_index)

    for item in approved_fields:
        field_index = item["field_index"]
        value = str(item["value"])

        if field_index < 0 or field_index >= len(original_fields):
            skipped.append({
                "field_index": field_index,
                "reason": "Field index is outside the detected form.",
            })
            continue

        original = original_fields[field_index]
        live = live_fields[field_index]

        # Compare stable field identity.
        identity_matches = (
            original.get("name") == live.get("name")
            and original.get("field_id") == live.get("field_id")
            and original.get("field_type") == live.get("field_type")
            and original.get("tag") == live.get("tag")
        )

        if not identity_matches:
            skipped.append({
                "field_index": field_index,
                "reason": "Field identity changed since detection.",
            })
            continue

        field_type = live.get("field_type")

        # Never autofill hidden fields.
        if original.get("is_hidden") or live.get("is_hidden"):
            skipped.append({
                "field_index": field_index,
                "reason": "Hidden fields cannot be autofilled.",
            })
            continue

        if field_type not in SUPPORTED_TYPES:
            skipped.append({
                "field_index": field_index,
                "reason": "Unsupported field type.",
            })
            continue

        if live.get("disabled") or live.get("readonly"):
            skipped.append({
                "field_index": field_index,
                "reason": "Field is disabled or read-only.",
            })
            continue

        # Radio groups require a locator for the specific approved
        # option because multiple radio buttons share the same name.
        if field_type == "radio_group":
            group_name = live.get("name")

            if not group_name:
                skipped.append({
                    "field_index": field_index,
                    "reason": "Radio group has no name.",
                })
                continue

            valid_options = [
                option
                for option in (live.get("options") or [])
                if str(option.get("value", "")) == value
                and not option.get("disabled", False)
            ]

            if len(valid_options) != 1:
                skipped.append({
                    "field_index": field_index,
                    "reason": (
                        "Approved value is not a unique enabled "
                        "option in this radio group."
                    ),
                })
                continue

            locator = form_locator.locator(
                'input[type="radio"]'
                + _attribute_selector("name", group_name)
                + _attribute_selector("value", value)
            )

        else:
            # Locate ordinary fields and individual radio controls.
            if live.get("name"):
                locator = form_locator.locator(
                    _attribute_selector("name", live["name"])
                )
            elif live.get("field_id"):
                locator = form_locator.locator(
                    _attribute_selector("id", live["field_id"])
                )
            else:
                skipped.append({
                    "field_index": field_index,
                    "reason": "Field has no stable identifier.",
                })
                continue

        # A locator must identify exactly one live element.
        if locator.count() != 1:
            skipped.append({
                "field_index": field_index,
                "reason": "Field could not be uniquely matched.",
            })
            continue

        try:
            if not locator.is_enabled():
                skipped.append({
                    "field_index": field_index,
                    "reason": "Field or selected option is disabled.",
                })
                continue

            if field_type == "select":
                valid_values = [
                    str(option["value"])
                    for option in (live.get("options") or [])
                    if not option.get("disabled", False)
                ]

                if value not in valid_values:
                    skipped.append({
                        "field_index": field_index,
                        "reason": "Value is not a valid dropdown option.",
                    })
                    continue

                locator.select_option(value)

                observed_value = locator.input_value()

            elif field_type in {"radio", "radio_group"}:

                # Individual radio buttons must match their detected
                # option value.
                if field_type == "radio":
                    if live.get("value") != value:
                        skipped.append({
                            "field_index": field_index,
                            "reason": (
                                "Approved value does not match "
                                "the detected radio option."
                            ),
                        })
                        continue

                # For radio groups, locator already identifies the
                # exact approved option using name and value.
                locator.check()

                if not locator.is_checked():
                    skipped.append({
                        "field_index": field_index,
                        "reason": "Radio button was not checked.",
                    })
                    continue

                observed_value = locator.get_attribute("value")

            else:
                locator.fill(value)
                observed_value = locator.input_value()

            # Verify that the actual browser value matches approval.
            if observed_value != value:
                skipped.append({
                    "field_index": field_index,
                    "reason": (
                        "The observed field value did not match "
                        "the approved value."
                    ),
                })
                continue

            filled.append({
                "field_index": field_index,
                "label": live.get("label"),
                "value": value,
                "observed_value": observed_value,
                "status": "filled",
            })

        except PlaywrightError as exc:
            skipped.append({
                "field_index": field_index,
                "reason": (
                    f"Could not fill field: {type(exc).__name__}"
                ),
            })

    return {
        "success": True,
        "filled_count": len(filled),
        "skipped_count": len(skipped),
        "filled": filled,
        "skipped": skipped,
        "submitted": False,
        "message": "Approved fields filled. Form was not submitted.",
    }


def autofill_form(
    url: str,
    form_index: int,
    original_form: dict,
    approved_fields: list[dict],
) -> dict:
    """Open a public application URL and fill approved fields only."""

    validate_public_url(url)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)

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
                            validate_public_url(route.request.url)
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

                    return _fill_detected_form(
                        page,
                        form_index,
                        original_form,
                        approved_fields,
                    )

                finally:
                    context.close()

            finally:
                browser.close()

    except (FormDetectionError, UnsafeURLError):
        raise

    except PlaywrightError as exc:
        logger.exception("Playwright autofill error")
        raise FormDetectionError(
            f"Autofill browser error: "
            f"{type(exc).__name__}: {str(exc)[:300]}"
        ) from exc

    except Exception as exc:
        logger.exception("Unexpected autofill error")
        raise FormDetectionError(
            f"Autofill failed: "
            f"{type(exc).__name__}: {str(exc)[:300]}"
        ) from exc


def autofill_local_html(
    html: str,
    form_index: int,
    original_form: dict,
    approved_fields: list[dict],
) -> dict:
    """Local fixture helper. Does not accept URLs or filesystem paths."""

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)

            try:
                page = browser.new_page()
                page.set_default_timeout(10000)
                page.set_content(html)

                return _fill_detected_form(
                    page,
                    form_index,
                    original_form,
                    approved_fields,
                )

            finally:
                browser.close()

    except (FormDetectionError, UnsafeURLError):
        raise

    except PlaywrightError as exc:
        raise FormDetectionError(
            f"Local autofill test failed: "
            f"{type(exc).__name__}: {str(exc)[:300]}"
        ) from exc
