
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.services.form_autofill import autofill_local_html


TEST_DIR = Path(__file__).parent

html_path = TEST_DIR / "startup_funding_application.html"
json_path = TEST_DIR / "detected_form.json"

html = html_path.read_text(encoding="utf-8")
detection = json.loads(json_path.read_text(encoding="utf-8"))

original_form = detection["forms"][0]

# These are explicit test approvals.
# Indexes correspond to the detected HTML fields.
approved_fields = [
    {"field_index": 0, "value": "Arjun Sharma"},
    {"field_index": 1, "value": "arjun@example.com"},
    {"field_index": 4, "value": "NovaTech Solutions"},
    {"field_index": 7, "value": "B2B SaaS"},
    {"field_index": 8, "value": "Pre-seed"},
]

result = autofill_local_html(
    html=html,
    form_index=0,
    original_form=original_form,
    approved_fields=approved_fields,
)

print(json.dumps(result, indent=2))

assert result["filled_count"] == 5, (
    f"Expected 5 filled fields, got {result['filled_count']}"
)

assert result["skipped_count"] == 0, (
    f"Expected 0 skipped fields, got {result['skipped_count']}"
)

for item in result["filled"]:
    assert item["value"] == item["observed_value"], (
        f"Value mismatch for field {item['field_index']}"
    )

assert result["submitted"] is False

print("\nLOCAL AUTOFILL TEST PASSED")
