import json
import sys
from pathlib import Path

# Add the backend directory to Python's import path.
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from playwright.sync_api import sync_playwright

from app.services.form_detection import EXTRACTION_SCRIPT


html_path = (
    Path(__file__).parent
    / "startup_funding_application.html"
)

html = html_path.read_text(encoding="utf-8")

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True)

    try:
        page = browser.new_page()
        page.set_content(html)

        forms = page.evaluate(EXTRACTION_SCRIPT)

        result = {
            "requested_url": "local://startup_funding_application",
            "final_url": "local://startup_funding_application",
            "page_title": page.title(),
            "form_count": len(forms),
            "forms": forms,
            "warnings": [],
        }

        output_path = html_path.parent / "detected_form.json"

        output_path.write_text(
            json.dumps(result, indent=2),
            encoding="utf-8",
        )

        print(json.dumps(result, indent=2))
        print(f"\nSaved detection output to: {output_path}")

    finally:
        browser.close()