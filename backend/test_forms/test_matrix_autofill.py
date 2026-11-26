
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.services.form_autofill import autofill_local_html


# A small local form representing one Jotform matrix row.
html = """
<!DOCTYPE html>
<html>
<body>
    <form>
        <div>
            <label for="input_7_0_0">Professionalism Excellent</label>
            <input
                type="radio"
                id="input_7_0_0"
                name="q7_q7_matrix5[0][0]"
                value="Excellent"
            >
        </div>

        <div>
            <label for="input_7_0_1">Professionalism Good</label>
            <input
                type="radio"
                id="input_7_0_1"
                name="q7_q7_matrix5[0][1]"
                value="Good"
            >
        </div>

        <div>
            <label for="input_7_0_2">Professionalism Average</label>
            <input
                type="radio"
                id="input_7_0_2"
                name="q7_q7_matrix5[0][2]"
                value="Average"
            >
        </div>

        <div>
            <label for="input_7_0_3">Professionalism Poor</label>
            <input
                type="radio"
                id="input_7_0_3"
                name="q7_q7_matrix5[0][3]"
                value="Poor"
            >
        </div>
    </form>
</body>
</html>
"""


# Mirrors the four detected fields.
original_form = {
    "form_id": None,
    "fields": [
        {
            "tag": "input",
            "field_type": "radio",
            "name": f"q7_q7_matrix5[0][{i}]",
            "field_id": f"input_7_0_{i}",
            "label": f"Professionalism {choice}",
            "value": choice,
            "required": True,
            "disabled": False,
            "readonly": False,
            "is_hidden": False,
            "options": [
                {
                    "label": f"Professionalism {choice}",
                    "value": choice,
                    "selected": False,
                    "disabled": False,
                }
            ],
        }
        for i, choice in enumerate(
            ["Excellent", "Good", "Average", "Poor"]
        )
    ],
}


# Explicitly approve Good (field index 1).
approved_fields = [
    {
        "field_index": 1,
        "value": "Good",
    }
]


result = autofill_local_html(
    html=html,
    form_index=0,
    original_form=original_form,
    approved_fields=approved_fields,
)

print(json.dumps(result, indent=2))


assert result["success"] is True
assert result["filled_count"] == 1
assert result["skipped_count"] == 0

filled_field = result["filled"][0]

assert filled_field["field_index"] == 1
assert filled_field["value"] == "Good"
assert filled_field["observed_value"] == "Good"
assert filled_field["status"] == "filled"

assert result["submitted"] is False

print("\nMATRIX RADIO AUTOFILL TEST PASSED")
