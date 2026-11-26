
from app.core.database import SessionLocal
from app.services.application_ai.knowledge_retriever import collect_knowledge
from app.services.application_ai.form_knowledge_lookup import (
    _matches_direct_record,
    _entity_identity,
    _load_available_entities,
)


db = SessionLocal()

try:
    records = collect_knowledge(db)

    founders = _load_available_entities(db)["founders"]
    linked_profile_ids = {item["entity_id"] for item in founders}

    print("\n========== FOUNDER OPTIONS ==========")
    print(founders)

    print("\n========== EVIDENCE RECORD ID 3 ==========")

    for item in records:
        if item["source_type"] == "evidence" and item["source_id"] == 3:
            print("Record:", item)

            matched = _matches_direct_record(
                item,
                "name",
                "founder",
                linked_profile_ids,
                {},
            )

            print("Matches founder name:", matched)

            print("Entity identity:", _entity_identity(item, "founder"))

            print(
                "Expected entity key:",
                f"profile:{item.get('entity_id')}",
            )

            break
    else:
        print("Evidence ID 3 was NOT found in collect_knowledge().")

finally:
    db.close()
