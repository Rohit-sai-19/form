
import re
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import (
    Profile,
    Company,
    Founder,
    ProfileFact,
    Document,
)
from app.models.evidence import EvidenceRecord

from app.services.application_ai.question_analyzer import analyze_question


STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were",
    "what", "who", "when", "where", "why", "how",
    "do", "does", "did", "can", "could", "would",
    "should", "will", "has", "have", "had",
    "tell", "me", "about", "please", "give", "us",
    "your", "our", "their", "its", "of", "in", "on",
    "at", "to", "for", "and", "or", "with", "from",
    "by", "describe", "explain", "provide",
    "company", "founder", "founders", "cofounder",
    "co-founder",
}


FIELD_ALIASES = {
    "name": {"name", "named", "identity", "fullname"},
    "email": {"email", "mail", "emailaddress"},
    "phone": {
        "phone", "mobile", "telephone", "contact",
        "contactnumber",
    },
    "location": {
        "location", "city", "country", "based", "address",
    },
    "bio": {
    "bio",
    "biography",
    "background",
    "professionalbackground",
    "professional_background",
    "personalbackground",
    "personal_background",
    "introduction",
    "profile",
    "about",
    "yourself",
   },
    "website": {
        "website", "url", "domain", "site", "linkedin",
    },
    "industry": {"industry", "sector", "domain", "businessarea"},
    "business_model": {
        "businessmodel", "monetization", "revenue",
        "b2b", "b2c", "saas",
    },
    "description": {
        "description", "product", "solution", "problem",
        "offering", "overview",
    },
    "stage": {
        "stage", "startupstage", "fundingstage",
        "preseed", "seed", "series",
    },
    "role": {"role", "position", "designation", "title", "cofounder"},
    "experience_years": {
        "experience", "years", "career",
        "workexperience", "professionalexperience",
    },
    "education": {
        "education", "degree", "qualification",
        "university", "college", "academic",
        "studied", "academicbackground",
    },
}


def tokenize(value: str) -> set[str]:
    return {
        word
        for word in re.findall(r"[a-z0-9]+", (value or "").lower())
        if len(word) > 1 and word not in STOP_WORDS
    }


def normalize_field(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())


def canonical_field(field: str) -> str | None:
    normalized = normalize_field(field)

    for canonical, aliases in FIELD_ALIASES.items():
        normalized_aliases = {
            normalize_field(alias) for alias in aliases
        }

        if normalized == normalize_field(canonical):
            return canonical

        if normalized in normalized_aliases:
            return canonical

    return None


def _serialize_timestamp(value: datetime | None) -> str | None:
    """
    Convert a database timestamp into an ISO 8601 string.

    This is metadata only. It does not indicate that a record
    has been verified or recently updated.
    """
    if value is None:
        return None

    return value.isoformat()


def _record(
    source_type: str,
    source_id: int,
    field: str,
    content: Any,
    **metadata,
):
    if content is None or not str(content).strip():
        return None

    return {
        "source_type": source_type,
        "source_id": source_id,
        "field": str(field),
        "content": str(content).strip(),
        **metadata,
    }


def _assess_reliability(item: dict) -> dict:
    """
    Assess whether available provenance is sufficient to
    assign an evidence reliability score.

    None means unknown, not unreliable.
    """

    source = item.get("source_type")

    if source == "profile_fact":
        return {
            "reliability_score": None,
            "reliability_status": "unassessed",
            "reliability_reason": (
                "Source and declared confidence are recorded, "
                "but their reliability semantics have not "
                "yet been established."
            ),
        }

    if source == "document":
        return {
            "reliability_score": None,
            "reliability_status": "unassessed",
            "reliability_reason": (
                "Document processing metadata is available, "
                "but document authorship and verification "
                "are not established."
            ),
        }

    return {
        "reliability_score": None,
        "reliability_status": "unassessed",
        "reliability_reason": (
            "No explicit verification or source reliability "
            "metadata is available for this record."
        ),
    }


def collect_knowledge(db: Session) -> list[dict]:
    records = []

    # ---------------------------------------------------------
    # Profile records
    # ---------------------------------------------------------

    profiles = db.scalars(
        select(Profile).order_by(Profile.id.desc())
    ).all()

    for obj in profiles:
        fields = {
            "name": obj.name,
            "email": obj.email,
            "phone": obj.phone,
            "location": obj.location,
            "bio": obj.bio,
            "linkedin_url": obj.linkedin_url,
            "website_url": obj.website_url,
            "additional_data": obj.extra_data,
        }

        for field, value in fields.items():
            item = _record(
                "profile",
                obj.id,
                field,
                value,
                entity_key=f"profile:{obj.id}",
                record_created_at=_serialize_timestamp(obj.created_at),
            )

            if item:
                records.append(item)

    # ---------------------------------------------------------
    # Company records
    # ---------------------------------------------------------

    companies = db.scalars(
        select(Company).order_by(Company.id.desc())
    ).all()

    for obj in companies:
        fields = {
            "name": obj.name,
            "website": obj.website,
            "industry": obj.industry,
            "business_model": obj.business_model,
            "description": obj.description,
            "stage": obj.stage,
            "location": obj.location,
        }

        for field, value in fields.items():
            item = _record(
                "company",
                obj.id,
                field,
                value,
                entity_key=f"company:{obj.id}",
                record_created_at=_serialize_timestamp(obj.created_at),
            )

            if item:
                records.append(item)

    # ---------------------------------------------------------
    # Founder records
    #
    # profile_id is retained as relationship metadata.
    # It is not an answerable evidence field.
    #
    # Founder currently has no created_at column.
    # ---------------------------------------------------------

    founders = db.scalars(
        select(Founder).order_by(Founder.id.desc())
    ).all()

    for obj in founders:
        fields = {
            "role": obj.role,
            "experience_years": obj.experience_years,
            "education": obj.education,
        }

        for field, value in fields.items():
            item = _record(
                "founder",
                obj.id,
                field,
                value,
                linked_profile_id=obj.profile_id,
                entity_key=f"profile:{obj.profile_id}",
                record_created_at=None,
            )

            if item:
                records.append(item)

    # ---------------------------------------------------------
    # Evidence records
    # ---------------------------------------------------------

    founder_profile_by_id = {
        obj.id: obj.profile_id
        for obj in founders
    }

    evidence_records = db.scalars(
        select(EvidenceRecord)
        .where(
            EvidenceRecord.verification_status.notin_(
                ["REJECTED", "SUPERSEDED"]
            )
        )
        .order_by(EvidenceRecord.id.desc())
    ).all()

    for obj in evidence_records:

        if obj.entity_type == "profile":
            entity_key = f"profile:{obj.entity_id}"

        elif obj.entity_type == "company":
            entity_key = f"company:{obj.entity_id}"

        elif obj.entity_type == "founder":
            profile_id = founder_profile_by_id.get(obj.entity_id)

            if profile_id is None:
                continue

            entity_key = f"profile:{profile_id}"

        else:
            continue

        item = _record(
            "evidence",
            obj.id,
            obj.field_key,
            obj.value,
            entity_key=entity_key,
            entity_type=obj.entity_type,
            entity_id=obj.entity_id,
            verification_status=obj.verification_status,
            provenance_type=obj.provenance_type,
            original_source_type=obj.source_type,
            original_source_id=obj.source_id,
            original_source_field=obj.source_field,
            record_created_at=_serialize_timestamp(obj.created_at),
        )

        if item:
            records.append(item)


    # ---------------------------------------------------------
    # ProfileFact records
    #
    # These have no explicit profile/company/founder
    # relationship in the current database schema.
    # ---------------------------------------------------------

    facts = db.scalars(
        select(ProfileFact).order_by(ProfileFact.id.desc())
    ).all()

    for obj in facts:
        item = _record(
            "profile_fact",
            obj.id,
            obj.key,
            obj.value,
            recorded_source=obj.source,
            recorded_confidence=float(obj.confidence or 0),
            source_document_id=obj.source_document_id,
            record_created_at=_serialize_timestamp(obj.created_at),
        )

        if item:
            records.append(item)

    # ---------------------------------------------------------
    # Document records
    #
    # Documents have no explicit entity relationship
    # in the current database schema.
    # ---------------------------------------------------------

    chunk_size = 1400
    overlap = 180

    documents = db.scalars(
        select(Document).order_by(Document.id.desc())
    ).all()

    for obj in documents:
        content = (obj.extracted_text or "").strip()

        if not content:
            continue

        start = 0
        chunk_index = 0

        while start < len(content):
            chunk = content[start:start + chunk_size].strip()

            if chunk:
                records.append({
                    "source_type": "document",
                    "source_id": obj.id,
                    "field": obj.filename,
                    "content": chunk,
                    "chunk_index": chunk_index,
                    "document_filename": obj.filename,
                    "document_content_type": obj.content_type,
                    "document_status": obj.status,
                    "record_created_at": _serialize_timestamp(
                        obj.created_at
                    ),
                })

            if start + chunk_size >= len(content):
                break

            start += chunk_size - overlap
            chunk_index += 1

    # ---------------------------------------------------------
    # Active evidence takes precedence over matching legacy
    # structured fields for the same entity.
    # ---------------------------------------------------------

    active_evidence_fields = set()

    for item in records:
        if item["source_type"] != "evidence":
            continue

        canonical = canonical_field(item["field"])

        if canonical and item.get("entity_key"):
            active_evidence_fields.add(
                (item["entity_key"], canonical)
            )

    records = [
        item
        for item in records
        if not (
            item["source_type"] in {
                "profile",
                "company",
                "founder",
            }
            and item.get("entity_key")
            and canonical_field(item["field"]) is not None
            and (
                item["entity_key"],
                canonical_field(item["field"]),
            ) in active_evidence_fields
        )
    ]

    # ---------------------------------------------------------
    # Remove exact duplicate records
    # ---------------------------------------------------------

    unique = []
    seen = set()

    for item in records:
        key = (
            item["source_type"],
            item["source_id"],
            item["field"].lower(),
            item["content"].lower(),
            item.get("chunk_index"),
        )

        if key not in seen:
            seen.add(key)
            unique.append(item)

    return unique


def _scope_allows_record(
    scope: str | None,
    item: dict,
    linked_profile_ids: set[int],
) -> bool:

    source = item["source_type"]
    field = item["field"].lower()
    if source == "evidence":
        entity_type = item.get("entity_type")

        if scope == "company":
            return entity_type == "company"

        if scope == "founder":
            if entity_type == "founder":
                return True

            return (
                entity_type == "profile"
                and field == "name"
                and item["entity_id"] in linked_profile_ids
            )

        if scope == "profile":
            return entity_type in {"profile", "founder"}

        return True
    if scope == "company":
        return source in {
            "company",
            "profile_fact",
            "document",
        }

    if scope == "founder":
        if source == "profile":
            return (
                field == "name"
                and item["source_id"] in linked_profile_ids
            )

        return source in {
            "founder",
            "profile_fact",
            "document",
        }

    if scope == "profile":
        return source in {
            "profile",
            "founder",
            "profile_fact",
            "document",
        }

    return True


def _score_record(
    question_words: set[str],
    requested_fields: set[str],
    item: dict,
    scope: str | None,
) -> float:

    source = item["source_type"]
    field = item["field"]

    field_words = tokenize(field.replace("_", " "))
    content_words = tokenize(item["content"])

    overlap = question_words.intersection(
        field_words | content_words
    )

    field_overlap = question_words.intersection(field_words)

    score = 0.0

    # Match the requested information field.
    normalized_field = canonical_field(field)

    if normalized_field in requested_fields:
        score += 12.0

    # Match words in the stored field name.
    score += 4.0 * len(field_overlap)

    # Match question terminology against content.
    score += 1.5 * len(overlap)

    # Prefer directly structured records.
    if source in {"profile", "founder",     "company", "evidence"}:
        score += 2.0

    # Explicit verification status influences retrieval priority.
    if source == "evidence":
        verification_status = item.get("verification_status")

        if verification_status == "USER_CONFIRMED":
            score += 20.0

        elif verification_status == "PENDING_REVIEW":
            score += 1.0

        elif verification_status == "UNVERIFIED":
            score += 0.0

    # Apply entity scope relevance.
    if scope == "founder" and source == "founder":
        score += 3.0

    elif scope == "founder" and source == "profile":
        score += 2.0

    elif scope == "company" and source == "company":
        score += 3.0

    elif scope == "profile" and source == "profile":
        score += 3.0

    # ProfileFact confidence remains a ranking signal,
    # not proof of factual correctness.
    if source == "profile_fact":
        try:
            confidence = float(
                item.get("recorded_confidence", 0)
            )
        except (TypeError, ValueError):
            confidence = 0.0

        confidence = max(0.0, min(1.0, confidence))
        score += confidence * 3.0

    # Give documents a small relevance bonus when they
    # contain multiple question terms.
    if source == "document" and len(overlap) >= 2:
        score += 2.0

    # Founder name can help answer founder-related questions.
    if (
        scope == "founder"
        and source == "profile"
        and field == "name"
    ):
        score += 2.0

    return score


def retrieve_relevant_evidence(
    question: str,
    records: list[dict],
    limit: int = 8,
    max_context_chars: int = 9000,
) -> list[dict]:

    analysis = analyze_question(question)

    question_words = tokenize(question)

    if not question_words:
        return []

    scope = analysis["scope"]
    requested_fields = set(analysis["requested_fields"])

    # Find profile IDs linked to Founder rows.
    # Relationship metadata is not exposed as evidence.
    linked_profile_ids = {
        int(item["linked_profile_id"])
        for item in records
        if (
            item["source_type"] == "founder"
            and item.get("linked_profile_id") is not None
        )
    }

    ranked = []

    for item in records:
        if not _scope_allows_record(
            scope,
            item,
            linked_profile_ids,
        ):
            continue

        score = _score_record(
            question_words,
            requested_fields,
            item,
            scope,
        )

        if score > 0:
            ranked.append((score, item))

    # Highest relevance first. Stable ordering preserves
    # original order when two records have equal scores.
    ranked.sort(
        key=lambda pair: pair[0],
        reverse=True,
    )

    selected = []
    used_chars = 0

    for score, item in ranked:
        copy = dict(item)
        copy["retrieval_score"] = round(score, 2)

        reliability = _assess_reliability(item)
        copy.update(reliability)   
        
        size = (
            len(copy["content"])
            + len(copy["field"])
            + 100
        )

        if len(selected) >= limit:
            continue

        if used_chars + size > max_context_chars:
            continue

        selected.append(copy)
        used_chars += size

    return selected


def public_evidence(records: list[dict]) -> list[dict]:
    result = []

    for item in records:
        result.append({
            "source_type": item["source_type"],
            "source_id": item["source_id"],
            "field": item["field"],
        })

    return result
