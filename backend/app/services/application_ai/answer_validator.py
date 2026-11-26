
import re


STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were",
    "of", "in", "on", "at", "to", "for", "and",
    "or", "with", "from", "by", "has", "have",
    "his", "her", "their", "its", "he", "she",
}


def _tokens(value: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+", (value or "").lower())
        if token not in STOP_WORDS
    }


def _normalize(value: str) -> str:
    return " ".join(
        re.findall(r"[a-z0-9]+", (value or "").lower())
    )


def _experience_supported(content: str, answer: str) -> bool:
    try:
        years = float(content)
    except (ValueError, TypeError):
        return False

    # Match the numeric value, allowing 3.0 to match 3.
    numbers = re.findall(r"\b\d+(?:\.\d+)?\b", answer)

    numeric_match = any(
        abs(float(number) - years) < 0.001
        for number in numbers
    )

    answer_lower = answer.lower()

    has_experience_context = bool(
        re.search(r"\b(year|years|experience|experienced)\b", answer_lower)
    )

    return numeric_match and has_experience_context


def _evidence_supports_answer(item: dict, answer: str) -> bool:
    content = str(item.get("content", "")).strip()

    if not content or not answer.strip():
        return False

    field = str(item.get("field", "")).lower()

    # Special handling for numeric experience values.
    if field == "experience_years":
        return _experience_supported(content, answer)

    normalized_content = _normalize(content)
    normalized_answer = _normalize(answer)

    if not normalized_content:
        return False

    # Strongest match: the complete evidence value appears in the answer.
    if normalized_content in normalized_answer:
        return True

    content_tokens = _tokens(content)
    answer_tokens = _tokens(answer)

    if not content_tokens:
        return False

    # For short structured fields, require all meaningful value tokens.
    if item.get("source_type") in {"profile", "founder", "company"}:
        return content_tokens.issubset(answer_tokens)

    # For longer facts and document passages, use a stricter overlap threshold.
    if len(content_tokens) >= 3:
        overlap = content_tokens.intersection(answer_tokens)
        return len(overlap) >= 3 and (
            len(overlap) / len(content_tokens)
        ) >= 0.5

    return content_tokens.issubset(answer_tokens)


def validate_model_answer(
    payload: dict,
    evidence: list[dict],
    max_length: int,
) -> tuple[str, str, list[str], list[dict]]:

    answer = payload.get("answer", "")
    status = payload.get("status", "")
    missing = payload.get("missing_information", [])
    used = payload.get("used_evidence", [])

    if not isinstance(answer, str):
        raise ValueError("Model answer field must be a string.")

    if status not in ("generated", "needs_information"):
        raise ValueError("Invalid model answer status.")

    if not isinstance(missing, list) or not all(
        isinstance(value, str) for value in missing
    ):
        raise ValueError(
            "Model missing_information must be a list of strings."
        )

    if not isinstance(used, list):
        raise ValueError("Model used_evidence must be a list.")

    # Validate the model-provided indexes.
    model_indexes = set()

    for value in used:
        if (
            isinstance(value, int)
            and not isinstance(value, bool)
            and 0 <= value < len(evidence)
        ):
            model_indexes.add(value)

    # An answer that is missing or explicitly unsupported
    # must not carry unrelated evidence.
    if not answer.strip() or status != "generated":
        return (
            "",
            "needs_information",
            missing or [
                "The available evidence does not provide enough information to answer this question."
            ],
            [],
        )

    answer = answer.strip()

    if len(answer) > max_length:
        answer = answer[:max_length].rsplit(" ", 1)[0].rstrip()

    # Independently verify which retrieved records support the answer.
    verified_indexes = set()

    for index, item in enumerate(evidence):
        if _evidence_supports_answer(item, answer):
            verified_indexes.add(index)

    # Keep only model-selected evidence that also passes verification.
    verified_model_indexes = model_indexes.intersection(
        verified_indexes
    )

    # Include independently discovered supporting records.
    final_indexes = verified_model_indexes.union(verified_indexes)

    if not final_indexes:
        return (
            "",
            "needs_information",
            [
                "The generated answer could not be matched to its supporting evidence. Please review the answer and stored knowledge."
            ],
            [],
        )

    supporting_records = [
        evidence[index]
        for index in sorted(final_indexes)
    ]

    return answer, "generated", [], supporting_records
