
import json

from app.core.database import SessionLocal
from app.services.application_ai.form_interpreter import interpret_form
from app.services.application_ai.form_knowledge_lookup import (
    lookup_form_knowledge,
)

with open("test_forms/jotform_detected.json", "r", encoding="utf-8") as file:
    detected_data = json.load(file)

db = SessionLocal()

try:
    for detected_form in detected_data["forms"]:
        interpreted_form = interpret_form(detected_form)

        print(
            "Interpreted fields:",
            len(interpreted_form.get("interpreted_fields", [])),
        )

        result = lookup_form_knowledge(
            interpreted_form=interpreted_form,
            db=db,
            selected_founder_id=1,
            selected_company_id=1,
        )

        print(json.dumps(result, indent=2, ensure_ascii=False))

finally:
    db.close()
