import json

from playwright.sync_api import sync_playwright

from app.services.form_detection import EXTRACTION_SCRIPT
from app.services.form_autofill import autofill_local_html


HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Radio Group Test</title>
</head>
<body>
    <form id="radio-test-form">
        <fieldset>
            <legend>How did you interact with this VC firm?</legend>

            <label>
                <input type="radio" name="interaction" value="Email">
                Email
            </label>

            <label>
                <input type="radio" name="interaction" value="Phone">
                Phone
            </label>

            <label>
                <input type="radio" name="interaction" value="Referral" disabled>
                Referral
            </label>
        </fieldset>
    </form>
</body>
</html>
"""


def detect_local_form():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)

        try:
            page = browser.new_page()
            page.set_content(HTML)

            forms = page.evaluate(EXTRACTION_SCRIPT)

            assert len(forms) == 1, (
                f"Expected one form, got {len(forms)}"
            )

            return forms[0]

        finally:
            browser.close()


def main():
    original_form = detect_local_form()

    fields = original_form["fields"]

    assert len(fields) == 1, (
        f"Expected one grouped field, got {len(fields)}"
    )

    assert fields[0]["field_type"] == "radio_group", (
        f"Expected radio_group, got {fields[0]['field_type']}"
    )

    print("RADIO GROUP DETECTION PASSED")

    # Test 1: Explicitly approved enabled option.
    result = autofill_local_html(
        html=HTML,
        form_index=0,
        original_form=original_form,
        approved_fields=[
            {
                "field_index": 0,
                "value": "Phone",
            }
        ],
    )

    print(json.dumps(result, indent=2))

    assert result["filled_count"] == 1
    assert result["skipped_count"] == 0
    assert result["filled"][0]["observed_value"] == "Phone"
    assert result["submitted"] is False

    print("RADIO GROUP AUTOFILL TEST PASSED")

    # Test 2: A disabled option must not be selected.
    disabled_result = autofill_local_html(
        html=HTML,
        form_index=0,
        original_form=original_form,
        approved_fields=[
            {
                "field_index": 0,
                "value": "Referral",
            }
        ],
    )

    print(json.dumps(disabled_result, indent=2))

    assert disabled_result["filled_count"] == 0
    assert disabled_result["skipped_count"] == 1
    assert disabled_result["submitted"] is False

    print("DISABLED RADIO OPTION TEST PASSED")


if __name__ == "__main__":
    main()
