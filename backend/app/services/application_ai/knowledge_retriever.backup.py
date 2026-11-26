import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Profile, Company, Founder, ProfileFact, Document

STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "what", "who", "when",
    "where", "why", "how", "do", "does", "did", "can", "could", "would",
    "should", "will", "has", "have", "had", "tell", "me", "about", "please",
    "give", "us", "your", "our", "their", "its", "of", "in", "on", "at",
    "to", "for", "and", "or", "with", "from", "by", "describe", "explain",
    "provide", "company", "founder", "founders", "cofounder", "co-founder",
}

FIELD_ALIASES = {
    "name": {"name", "named", "identity"},
    "email": {"email", "mail", "emailaddress"},
    "phone": {"phone", "mobile", "telephone", "contact"},
    "location": {"location", "city", "country", "based", "address"},
    "bio": {"bio", "background", "introduction", "profile", "about", "yourself"},
    "website": {"website", "url", "domain", "site", "linkedin"},
    "industry": {"industry", "sector", "domain", "businessarea"},
    "business_model": {"businessmodel", "monetization", "b2b", "b2c", "saas"},
    "description": {"description", "product", "solution", "problem", "offering", "overview"},
    "stage": {"stage", "startupstage", "fundingstage", "preseed", "seed", "series"},
    "role": {"role", "position", "designation", "title"},
    "experience_years": {"experience", "years", "career", "workexperience"},
    "education": {"education", "degree", "qualification", "university", "college", "academic"},
}

def tokenize(value: str) -> set[str]:
    return {
        word for word in re.findall(r"[a-z0-9]+", (value or "").lower())
        if len(word) > 1 and word not in STOP_WORDS
    }

def _record(source_type: str, source_id: int, field: str, content: Any, **metadata):
    if content is None or not str(content).strip():
        return None
    return {
        "source_type": source_type,
        "source_id": source_id,
        "field": str(field),
        "content": str(content).strip(),
        **metadata,
    }

def collect_knowledge(db: Session) -> list[dict]:
    records = []

    for obj in db.scalars(select(Profile).order_by(Profile.id.desc())).all():
        fields = {
            "name": obj.name, "email": obj.email, "phone": obj.phone,
            "location": obj.location, "bio": obj.bio,
            "linkedin_url": obj.linkedin_url, "website_url": obj.website_url,
            "additional_data": obj.extra_data,
        }
        for field, value in fields.items():
            item = _record("profile", obj.id, field, value)
            if item:
                records.append(item)

    for obj in db.scalars(select(Company).order_by(Company.id.desc())).all():
        fields = {
            "name": obj.name, "website": obj.website, "industry": obj.industry,
            "business_model": obj.business_model, "description": obj.description,
            "stage": obj.stage, "location": obj.location,
        }
        for field, value in fields.items():
            item = _record("company", obj.id, field, value)
            if item:
                records.append(item)

    for obj in db.scalars(select(Founder).order_by(Founder.id.desc())).all():
        fields = {
            "profile_id": obj.profile_id, "role": obj.role,
            "experience_years": obj.experience_years, "education": obj.education,
        }
        for field, value in fields.items():
            item = _record("founder", obj.id, field, value)
            if item:
                records.append(item)

    for obj in db.scalars(select(ProfileFact).order_by(ProfileFact.id.desc())).all():
        item = _record(
            "profile_fact", obj.id, obj.key, obj.value,
            recorded_source=obj.source,
            recorded_confidence=obj.confidence,
            source_document_id=obj.source_document_id,
        )
        if item:
            records.append(item)

    # Chunk long documents so a large upload does not become one huge prompt.
    chunk_size, overlap = 1400, 180
    for obj in db.scalars(select(Document).order_by(Document.id.desc())).all():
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
                })
            if start + chunk_size >= len(content):
                break
            start += chunk_size - overlap
            chunk_index += 1

    # Deduplicate only identical values from the same record and field.
    unique, seen = [], set()
    for item in records:
        key = (
            item["source_type"], item["source_id"], item["field"].lower(),
            item["content"].lower(), item.get("chunk_index"),
        )
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique

def _entity_scope(question: str) -> str | None:
    q = question.lower()
    if re.search(r"\b(founder|founders|co-founder|cofounder)\b", q):
        return "founder"
    if re.search(r"\b(company|startup|business|venture|organisation|organization)\b", q):
        return "company"
    if re.search(r"\b(founder|personal|my|your|profile|individual)\b", q):
        return "profile"
    return None

def _field_hints(question: str) -> set[str]:
    words = tokenize(question)
    hints = set()
    for field, aliases in FIELD_ALIASES.items():
        if words.intersection(aliases) or field.replace("_", "") in words:
            hints.add(field)
    # Keep common compound field names searchable.
    q = question.lower()
    if "business model" in q:
        hints.add("business_model")
    if "years of experience" in q:
        hints.add("experience_years")
    return hints

def retrieve_relevant_evidence(question: str, records: list[dict], limit: int = 8,
                               max_context_chars: int = 9000) -> list[dict]:
    q_words = tokenize(question)
    if not q_words:
        return []

    scope = _entity_scope(question)
    field_hints = _field_hints(question)

    # Founder names are stored on linked Profile records; include only profiles
    # referenced by Founder rows when the question asks about a founder.
    linked_profile_ids = {
        int(item["content"]) for item in records
        if item["source_type"] == "founder" and item["field"] == "profile_id"
        and str(item["content"]).isdigit()
    }

    ranked = []
    for item in records:
        source = item["source_type"]
        field = item["field"].lower()

        if scope == "company" and source not in {"company", "profile_fact", "document"}:
            continue
        if scope == "founder":
            if source == "profile" and not (
                field == "name" and item["source_id"] in linked_profile_ids
            ):
                continue
            if source not in {"founder", "profile", "profile_fact", "document"}:
                continue
        if scope == "profile" and source not in {"profile", "founder", "profile_fact", "document"}:
            continue

        field_words = tokenize(field.replace("_", " "))
        content_words = tokenize(item["content"])
        overlap = q_words.intersection(field_words | content_words)
        field_overlap = q_words.intersection(field_words)

        score = 0.0
        score += 5.0 * len(field_overlap)
        score += 1.0 * len(overlap)
        if field in field_hints or field.replace("_", "") in field_hints:
            score += 4.0
        if source == "document" and len(overlap) >= 2:
            score += 1.5
        if scope == "company" and source == "company":
            score += 3.0
        if scope == "founder" and source in {"founder", "profile"}:
            score += 2.0
        if scope == "profile" and source == "profile":
            score += 2.0

        if score > 0:
            ranked.append((score, item))

    ranked.sort(key=lambda pair: pair[0], reverse=True)

    selected, used_chars = [], 0
    for score, item in ranked:
        # A company-name question must not pull a person's profile name.
        if scope == "company" and item["source_type"] == "profile":
            continue
        copy = dict(item)
        copy["retrieval_score"] = round(score, 2)
        size = len(copy["content"]) + len(copy["field"]) + 80
        if len(selected) >= limit or used_chars + size > max_context_chars:
            continue
        selected.append(copy)
        used_chars += size
    return selected

def public_evidence(records: list[dict]) -> list[dict]:
    result = []
    for item in records:
        entry = {
            "source_type": item["source_type"],
            "source_id": item["source_id"],
            "field": item["field"],
        }
        result.append(entry)
    return result
