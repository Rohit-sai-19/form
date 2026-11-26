
import re
from collections import defaultdict
from typing import Any

from app.services.application_ai.knowledge_retriever import canonical_field
from app.services.application_ai.question_analyzer import analyze_question


# Higher values represent stronger verification.
VERIFICATION_PRIORITY = {
    "USER_CONFIRMED": 3,
    "UNVERIFIED": 2,
    "PENDING_REVIEW": 1,
    "UNASSESSED": 1,
}

EXCLUDED_STATUSES = {
    "REJECTED",
    "SUPERSEDED",
}


def normalize_value(value: Any, field: str) -> str:
    text = str(value or "").strip().casefold()

    if field == "experience_years":
        match = re.fullmatch(
            r"\s*(-?\d+(?:\.\d+)?)\s*(?:years?|yrs?)?\s*",
            text,
        )

        if match:
            try:
                return f"number:{float(match.group(1)):g}"
            except ValueError:
                pass

    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _verification_status(item: dict) -> str:
    return str(
        item.get("verification_status") or "UNASSESSED"
    ).upper()


def _verification_priority(item: dict) -> int:
    status = _verification_status(item)
    return VERIFICATION_PRIORITY.get(status, 1)

def _scope_allows_record(item: dict, scope: str | None) -> bool:
    source_type = item.get("source_type")
    entity_type = item.get("entity_type")
    field = str(item.get("field", "")).lower()

    if scope == "founder":
        if source_type == "founder":
            return True

        if source_type == "evidence":
            return (
                entity_type == "founder"
                or (
                    entity_type == "profile"
                    and field == "name"
                )
            )

        return (
            source_type == "profile"
            and field == "name"
        )

    if scope == "company":
        if source_type == "evidence":
            return entity_type == "company"

        return source_type == "company"

    if scope == "profile":
        if source_type == "evidence":
            return entity_type in {"profile", "founder"}

        return source_type in {"profile", "founder"}

    return True

def _collect_groups(
    records: list[dict],
    question: str,
) -> dict:
    analysis = analyze_question(question)

    requested_fields = set(
        analysis.get("requested_fields", [])
    )
    scope = analysis.get("scope")

    if not requested_fields:
        return {}

    grouped = defaultdict(list)

    for item in records:
        entity_key = item.get("entity_key")

        # Compare only records explicitly linked to an entity.
        if not entity_key:
            continue

        status = _verification_status(item)

        if status in EXCLUDED_STATUSES:
            continue

        if not _scope_allows_record(item, scope):
            continue

        field = canonical_field(
            str(item.get("field", ""))
        )

        if field not in requested_fields:
            continue

        normalized = normalize_value(
            item.get("content"),
            field,
        )

        if not normalized:
            continue

        grouped[(entity_key, field)].append({
            **item,
            "normalized_value": normalized,
            "verification_status": status,
            "verification_priority": _verification_priority(item),
        })

    return grouped


def _distinct_values(items: list[dict]) -> dict:
    distinct = {}

    for item in items:
        normalized = item["normalized_value"]

        distinct.setdefault(normalized, []).append(item)

    return distinct


def _summarize_values(items: list[dict]) -> list[dict]:
    return [
        {
            "source_type": item.get("source_type"),
            "source_id": item.get("source_id"),
            "field": item.get("field"),
            "value": item.get("content"),
            "verification_status": item.get(
                "verification_status",
                "UNASSESSED",
            ),
            "verification_priority": item.get(
                "verification_priority",
                1,
            ),
            "evidence_id": item.get("evidence_id"),
        }
        for item in items
    ]


def detect_conflicts(
    records: list[dict],
    question: str,
) -> list[dict]:
    """
    Return blocking conflicts.

    Different values at the same highest verification priority
    require review. Lower-priority disagreements are warnings,
    not blocking conflicts.
    """
    grouped = _collect_groups(records, question)
    conflicts = []

    for (entity_key, field), items in grouped.items():
        distinct = _distinct_values(items)

        if len(distinct) <= 1:
            continue

        highest_priority = max(
            item["verification_priority"]
            for item in items
        )

        highest_priority_items = [
            item
            for item in items
            if item["verification_priority"] == highest_priority
        ]

        highest_priority_values = {
            item["normalized_value"]
            for item in highest_priority_items
        }

        # Multiple different values at the highest priority
        # are a blocking conflict.
        if len(highest_priority_values) <= 1:
            continue

        conflicts.append({
            "entity_key": entity_key,
            "field": field,
            "severity": "blocking",
            "highest_priority": highest_priority,
            "values": _summarize_values(items),
        })

    return conflicts


def detect_review_warnings(
    records: list[dict],
    question: str,
) -> list[dict]:
    """
    Return lower-priority disagreements that do not block
    answer generation.
    """
    grouped = _collect_groups(records, question)
    warnings = []

    for (entity_key, field), items in grouped.items():
        distinct = _distinct_values(items)

        if len(distinct) <= 1:
            continue

        highest_priority = max(
            item["verification_priority"]
            for item in items
        )

        highest_priority_items = [
            item
            for item in items
            if item["verification_priority"] == highest_priority
        ]

        highest_priority_values = {
            item["normalized_value"]
            for item in highest_priority_items
        }

        # Blocking conflicts are reported separately.
        if len(highest_priority_values) > 1:
            continue

        lower_priority_items = [
            item
            for item in items
            if item["verification_priority"] < highest_priority
        ]

        if not lower_priority_items:
            continue

        warnings.append({
            "entity_key": entity_key,
            "field": field,
            "severity": "review",
            "preferred_priority": highest_priority,
            "values": _summarize_values(items),
        })

    return warnings


def describe_conflicts(conflicts: list[dict]) -> list[str]:
    messages = []

    for conflict in conflicts:
        field = conflict["field"]
        values = conflict["values"]

        descriptions = [
            (
                f"{item['value']} "
                f"({item['source_type']} #{item['source_id']}, "
                f"{item['verification_status']})"
            )
            for item in values
        ]

        messages.append(
            f"Conflicting values were found for {field}: "
            + "; ".join(descriptions)
            + ". Multiple values have the same highest verification "
            "priority. Please review and resolve this information."
        )

    return messages


def describe_review_warnings(
    warnings: list[dict],
) -> list[str]:
    messages = []

    for warning in warnings:
        field = warning["field"]
        values = warning["values"]

        descriptions = [
            (
                f"{item['value']} "
                f"({item['source_type']} #{item['source_id']}, "
                f"{item['verification_status']})"
            )
            for item in values
        ]

        messages.append(
            f"Different values were found for {field}: "
            + "; ".join(descriptions)
            + ". The higher-priority value can be used, "
            "but the lower-priority information should be reviewed."
        )

    return messages
