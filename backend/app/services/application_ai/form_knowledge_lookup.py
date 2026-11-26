from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Founder, Profile, Company

from app.services.application_ai.knowledge_retriever import (
    collect_knowledge,
    tokenize,
)


DIRECT_FIELD_MAP = {
    "founder": {
        "name": {("profile", "name"), ("evidence", "name")},
        "email": {("profile", "email"), ("evidence", "email")},
        "phone": {("profile", "phone"), ("evidence", "phone")},
        "location": {("profile", "location"), ("evidence", "location")},
        "bio": {("profile", "bio"), ("evidence", "bio")},
        "linkedin_url": {
            ("profile", "linkedin_url"),
            ("evidence", "linkedin_url"),
        },
        "website_url": {
            ("profile", "website_url"),
            ("evidence", "website_url"),
        },
        "role": {("founder", "role"), ("evidence", "role")},
        "experience_years": {
            ("founder", "experience_years"),
            ("evidence", "experience_years"),
        },
        "education": {
            ("founder", "education"),
            ("evidence", "education"),
        },
    },
    "company": {
        "name": {("company", "name"), ("evidence", "name")},
        "website_url": {
            ("company", "website"),
            ("company", "website_url"),
            ("evidence", "website"),
            ("evidence", "website_url"),
        },
        "location": {("company", "location"), ("evidence", "location")},
        "industry": {("company", "industry"), ("evidence", "industry")},
        "business_model": {
            ("company", "business_model"),
            ("evidence", "business_model"),
        },
        "description": {
            ("company", "description"),
            ("evidence", "description"),
        },
        "stage": {("company", "stage"), ("evidence", "stage")},
    },
}


def _normalize(value: str | None) -> str:
    return "".join(
        character
        for character in (value or "").lower()
        if character.isalnum()
    )


def _entity_identity(item: dict, scope: str):
    """
    Return the logical entity identity.

    Founder records use profile:<Profile.id>.
    Company records use company:<Company.id>.
    """

    entity_key = item.get("entity_key")

    if not entity_key:
        return None, None

    expected_prefix = "profile" if scope == "founder" else "company"

    if not entity_key.startswith(f"{expected_prefix}:"):
        return None, None

    try:
        entity_id = int(entity_key.split(":", 1)[1])
    except (ValueError, IndexError):
        return None, None

    return entity_key, entity_id


def _matches_direct_record(
    item: dict,
    canonical_field: str,
    scope: str,
    linked_profile_ids: set[int],
    founder_profile_by_id: dict[int, int],
) -> bool:

    source_type = item["source_type"]
    field = _normalize(item["field"])

    allowed = DIRECT_FIELD_MAP.get(scope, {}).get(
        canonical_field,
        set(),
    )

    normalized_allowed = {
        (source, _normalize(stored_field))
        for source, stored_field in allowed
    }

    if (source_type, field) not in normalized_allowed:
        return False

    if source_type == "company":
        return scope == "company"

    if source_type == "founder":
        return (
            scope == "founder"
            and item.get("linked_profile_id") in linked_profile_ids
        )

    if source_type == "profile":
        return (
            scope == "founder"
            and item["source_id"] in linked_profile_ids
        )

    if source_type == "evidence":
        entity_type = item.get("entity_type")
        entity_id = item.get("entity_id")

        if scope == "company":
            return entity_type == "company"

        if scope == "founder":
            if entity_type == "founder":
                return entity_id in founder_profile_by_id

            if entity_type == "profile":
                return entity_id in linked_profile_ids

    return False


def _public_candidate(
    item: dict,
    logical_entity_type: str | None = None,
    logical_entity_id: int | None = None,
    entity_key: str | None = None,
) -> dict:

    source_type = item["source_type"]
    source_entity_type = item.get("entity_type")

    if source_entity_type is None:
        if source_type in {"profile", "founder", "company"}:
            source_entity_type = source_type

    source_entity_id = item.get("entity_id")

    if source_entity_id is None and source_type in {
        "profile",
        "founder",
        "company",
    }:
        source_entity_id = item["source_id"]

    return {
        "source_type": source_type,
        "source_id": item["source_id"],
        "field": item["field"],
        "value": item["content"],
        "entity_type": logical_entity_type,
        "entity_id": logical_entity_id,
        "entity_key": entity_key,
        "source_entity_type": source_entity_type,
        "source_entity_id": source_entity_id,
        "verification_status": item.get("verification_status"),
        "provenance_type": item.get("provenance_type"),
        "requires_review": True,
    }


def _find_supplementary_records(
    field: dict,
    records: list[dict],
    canonical_field: str,
) -> list[dict]:

    label = field.get("label") or ""
    question = field.get("interpreted_question") or ""

    search_words = tokenize(
        f"{label} {question} {canonical_field}"
    )

    if not search_words:
        return []

    results = []

    for item in records:
        if item["source_type"] not in {
            "profile_fact",
            "document",
        }:
            continue

        field_words = tokenize(item["field"])
        content_words = tokenize(item["content"])

        overlap = search_words.intersection(
            field_words | content_words
        )

        if len(overlap) < 2:
            continue

        results.append({
            **_public_candidate(item),
            "matching_terms": sorted(overlap),
            "reason": (
                "This information has no explicit founder/company "
                "relationship and requires manual verification."
            ),
        })

    results.sort(
        key=lambda item: len(item["matching_terms"]),
        reverse=True,
    )

    return results[:3]


def _load_available_entities(db: Session) -> dict:
    """
    Load the complete founder and company selection lists.

    Founder IDs returned here are Profile.id values.
    Only profiles linked to a Founder record are offered.
    """

    founder_rows = db.execute(
        select(Profile.id, Profile.name)
        .join(Founder, Founder.profile_id == Profile.id)
        .distinct()
        .order_by(Profile.id)
    ).all()

    company_rows = db.execute(
        select(Company.id, Company.name)
        .order_by(Company.id)
    ).all()

    return {
        "founders": [
            {
                "entity_type": "founder",
                "entity_id": row.id,
                "name": row.name,
            }
            for row in founder_rows
        ],
        "companies": [
            {
                "entity_type": "company",
                "entity_id": row.id,
                "name": row.name,
            }
            for row in company_rows
        ],
    }


def _build_entity_groups(
    matched_items: list[dict],
    records: list[dict],
    scope: str,
    available_entities: list[dict],
) -> dict:
    """
    Build groups from ALL available entities, not just entities
    that happen to contain a value for the current field.
    """

    groups = {}

    prefix = "profile" if scope == "founder" else "company"

    for entity in available_entities:
        entity_id = entity["entity_id"]
        entity_key = f"{prefix}:{entity_id}"

        groups[entity_key] = {
            "entity_type": scope,
            "entity_id": entity_id,
            "entity_key": entity_key,
            "name": entity["name"],
            "matched": [],
        }

    for item in matched_items:
        entity_key, entity_id = _entity_identity(item, scope)

        if entity_key not in groups:
            continue

        groups[entity_key]["matched"].append(
            _public_candidate(
                item,
                scope,
                entity_id,
                entity_key,
            )
        )

    return groups


def _select_application_entity(
    scope: str,
    selected_founder_id: int | None,
    selected_company_id: int | None,
    available_entities: dict,
):
    """
    Resolve the one application-level entity for this scope.

    When only one entity exists, it can be used as the lookup
    context. When multiple exist, an explicit selection is needed.
    """

    if scope == "founder":
        selected_id = selected_founder_id
        options = available_entities["founders"]
    else:
        selected_id = selected_company_id
        options = available_entities["companies"]

    if selected_id is not None:
        selected = next(
            (
                item for item in options
                if item["entity_id"] == selected_id
            ),
            None,
        )

        if selected is None:
            return None, "entity_selection_invalid"

        return selected, "selected"

    if len(options) > 1:
        return None, "entity_selection_required"

    if len(options) == 1:
        return options[0], "selected"

    return None, "no_entities_available"


def lookup_form_knowledge(
    interpreted_form: dict,
    db: Session,
    selected_founder_id: int | None = None,
    selected_company_id: int | None = None,
) -> dict:
    """
    Find stored knowledge for every interpreted application field.

    Entity selection is application-level:
    - One selected founder is used for all founder fields.
    - One selected company is used for all company fields.

    This function does not approve candidates, generate answers,
    fill fields, select options, or submit applications.
    """

    records = collect_knowledge(db)

    founders = db.scalars(
        select(Founder)
    ).all()

    founder_profile_by_id = {
        founder.id: founder.profile_id
        for founder in founders
    }

    linked_profile_ids = set(
        founder_profile_by_id.values()
    )

    available_entities = _load_available_entities(db)

    selected_founder, founder_selection_status = (
        _select_application_entity(
            "founder",
            selected_founder_id,
            selected_company_id,
            available_entities,
        )
    )

    selected_company, company_selection_status = (
        _select_application_entity(
            "company",
            selected_founder_id,
            selected_company_id,
            available_entities,
        )
    )

    selected_entities = {
        "founder_id": (
            selected_founder["entity_id"]
            if selected_founder
            else None
        ),
        "company_id": (
            selected_company["entity_id"]
            if selected_company
            else None
        ),
    }

    results = []

    for field in interpreted_form.get(
        "interpreted_fields", []
    ):

        canonical_field = field.get("canonical_field")
        scope = field.get("scope")

        base_result = {
            "review_status": field.get("review_status"),
            "is_hidden": field.get("is_hidden", False),
            "field_index": field.get("field_index"),
            "field_indexes": field.get("field_indexes", []),
            "field_name": field.get("field_name"),
            "field_type": field.get("field_type"),
            "label": field.get("label"),
            "canonical_field": canonical_field,
            "scope": scope,
            "required": field.get("required", False),
            "interpreted_question": field.get(
                "interpreted_question"
            ),
            "options": field.get("options", []),
            "matched": [],
            "supplementary": [],
            "entity_options": [],
            "selected_entity": None,
            "conflict": False,
        }
        if field.get("review_status") == "ignored_hidden_field":
            results.append({
        **base_result,
        "status": "ignored_hidden_field",
        "message": "Hidden technical or anti-spam field. Excluded from knowledge lookup.",
        })
            continue
        if field.get("review_status") == "needs_selection_review":
            results.append({
                **base_result,
                "status": "needs_selection_review",
                "message": (
                    "This field requires a user-selected option "
                    "before it can be filled."
                ),
            })
            continue

        if not canonical_field or scope not in {
            "founder",
            "company",
        }:
            results.append({
                **base_result,
                "status": "manual_review",
                "message": (
                    "The field could not be safely mapped "
                    "to a founder or company knowledge record."
                ),
            })
            continue

        if scope == "founder":
            selected_entity = selected_founder
            selection_status = founder_selection_status
            options = available_entities["founders"]
        else:
            selected_entity = selected_company
            selection_status = company_selection_status
            options = available_entities["companies"]

        groups = _build_entity_groups(
            [],
            records,
            scope,
            options,
        )

        matched_items = []

        for item in records:
            if _matches_direct_record(
                item,
                canonical_field,
                scope,
                linked_profile_ids,
                founder_profile_by_id,
            ):
                matched_items.append(item)

        groups = _build_entity_groups(
            matched_items,
            records,
            scope,
            options,
        )

        entity_options = list(groups.values())
        base_result["entity_options"] = entity_options

        supplementary = _find_supplementary_records(
            field,
            records,
            canonical_field,
        )

        base_result["supplementary"] = supplementary

        if selection_status == "entity_selection_invalid":
            results.append({
                **base_result,
                "status": "entity_selection_invalid",
                "message": (
                    "The selected application entity does not exist "
                    "or is not registered as the required entity type."
                ),
            })
            continue

        if selection_status == "entity_selection_required":
            results.append({
                **base_result,
                "status": "entity_selection_required",
                "message": (
                    f"Multiple {scope} records are available. "
                    f"Select the {scope} for this application "
                    "before reviewing its field information."
                ),
            })
            continue

        if selected_entity is None:
            if supplementary:
                status = "supplementary_review"
                message = (
                    "Potentially relevant information was found, "
                    "but no registered entity is available to "
                    "associate it with."
                )
            else:
                status = "needs_information"
                message = (
                    f"No registered {scope} is available and "
                    "no matching stored information was found."
                )

            results.append({
                **base_result,
                "status": status,
                "message": message,
            })
            continue

        selected_entity_id = selected_entity["entity_id"]
        selected_entity_key = (
            f"profile:{selected_entity_id}"
            if scope == "founder"
            else f"company:{selected_entity_id}"
        )

        selected_group = groups.get(selected_entity_key)

        if selected_group is None:
            # The selected entity is valid, but there is no
            # matching group for this particular field.
            selected_group = {
                "entity_type": scope,
                "entity_id": selected_entity_id,
                "entity_key": selected_entity_key,
                "name": selected_entity["name"],
                "matched": [],
            }

        base_result["selected_entity"] = {
            "entity_type": selected_group["entity_type"],
            "entity_id": selected_group["entity_id"],
            "entity_key": selected_group["entity_key"],
            "name": selected_group["name"],
        }

        matched_records = selected_group["matched"]
        base_result["matched"] = matched_records

        distinct_values = {
            item["value"].strip().casefold()
            for item in matched_records
            if item.get("value") is not None
        }

        conflict = len(distinct_values) > 1
        base_result["conflict"] = conflict

        if conflict:
            status = "conflict_review"
            message = (
                "Multiple different values were found "
                "for the selected entity. Resolve the "
                "conflict before using this information."
            )

        elif matched_records:
            status = "candidate_found_needs_review"
            message = (
                "Matching information was found for the "
                "selected application entity. Review its "
                "source and value before using it."
            )

        elif supplementary:
            status = "supplementary_review"
            message = (
                "No directly associated value was found for "
                "the selected entity. Potentially relevant "
                "unassociated information requires manual review."
            )

        else:
            status = "needs_information"
            message = (
                "No matching information was found for the "
                "selected application entity. The system will "
                "not use another entity's information."
            )

        results.append({
            **base_result,
            "status": status,
            "message": message,
        })

    return {
        "form_id": interpreted_form.get("form_id"),
        "form_name": interpreted_form.get("form_name"),
        "field_count": len(results),
        "available_entities": available_entities,
        "selected_entities": selected_entities,
        "results": results,
    }