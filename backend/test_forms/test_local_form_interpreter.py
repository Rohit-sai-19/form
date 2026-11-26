import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.services.application_ai.form_interpreter import interpret_form

input_path = Path(__file__).parent / "detected_form.json"

data = json.loads(input_path.read_text(encoding="utf-8"))

for form in data["forms"]:
    result = interpret_form(form)

    print("\n========== FORM INTERPRETER RESULTS ==========")
    print(json.dumps(result, indent=2))
