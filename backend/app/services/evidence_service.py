
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import (
    Profile,
    Company,
    Founder,
    ProfileFact,
    Document,
)
from app.models.evidence import (
    EvidenceRecord,
    EvidenceVerificationEvent,
)


# ---------------------------------------------------------
# Constants
# ---------------------------------------------------------

PROVENANCE_TYPES = {
    "USER_ENTERED",
    "DOCUMENT_EXTRACTED",
    "AI_EXTRACTED",
    "IMPORTED",
    "UNKNOWN",
}

VERIFICATION_STATUSES = {
    "UNVERIFIED",
    "PENDING_REVIEW",
    "USER_CONFIRMED",
    "REJECTED",
    "SUPERSEDED",
}

ACTOR_TYPES = {
    "USER",
    "SYSTEM",
    "AI",
    "IMPORT",
}

# Only these entity types can currently own evidence.
ENTITY_MODELS = {
    "profile": Profile,
    "company": Company,
    "founder": Founder,
}

# Supported internal evidence sources.
SOURCE_MODELS = {
    "profile": Profile,
    "company": Company,
    "founder": Founder,
    "profile_fact": ProfileFact,
    "document": Document,
}


# Allowed transitions initiated through the verification operation.
# SUPERSEDED is managed exclusively by supersede_evidence().
ALLOWED_TRANSITIONS = {
    "UNVERIFIED": {
        "PENDING_REVIEW",
        "USER_CONFIRMED",
        "REJECTED",
    },
    "PENDING_REVIEW": {
        "UNVERIFIED",
        "USER_CONFIRMED",
        "REJECTED",
    },
    "USER_CONFIRMED": {
        "PENDING_REVIEW",
        "REJECTED",
    },
    "REJECTED": set(),
    "SUPERSEDED": set(),
}


# ---------------------------------------------------------
# Exceptions
# ---------------------------------------------------------

class EvidenceError(Exception):
    """Base exception for evidence service errors."""


class EvidenceNotFoundError(EvidenceError):
    """Evidence or referenced entity was not found."""


class EvidenceValidationError(EvidenceError):
    """Evidence input or reference is invalid."""


class InvalidStatusTransitionError(EvidenceError):
    """Requested verification status transition is not allowed."""


# ---------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------

def _validate_actor(actor_type: str) -> str:
    actor_type = actor_type.strip().upper()

    if actor_type not in ACTOR_TYPES:
        raise EvidenceValidationError(
            f"Invalid actor type: {actor_type}"
        )

    return actor_type


def _validate_provenance(provenance_type: str) -> str:
    provenance_type = provenance_type.strip().upper()

    if provenance_type not in PROVENANCE_TYPES:
        raise EvidenceValidationError(
            f"Invalid provenance type: {provenance_type}"
        )

    return provenance_type


def _validate_entity(
    db: Session,
    entity_type: str,
    entity_id: int,
) -> str:
    entity_type = entity_type.strip().lower()

    model = ENTITY_MODELS.get(entity_type)

    if model is None:
        raise EvidenceValidationError(
            f"Unsupported entity type: {entity_type}"
        )

    if entity_id <= 0:
        raise EvidenceValidationError(
            "Entity ID must be greater than zero."
        )

    if db.get(model, entity_id) is None:
        raise EvidenceNotFoundError(
            f"{entity_type.capitalize()} with ID {entity_id} not found."
        )

    return entity_type


def _validate_source(
    db: Session,
    source_type: str | None,
    source_id: int | None,
) -> str | None:
    if source_type is None and source_id is None:
        return None

    if source_type is None or source_id is None:
        raise EvidenceValidationError(
            "source_type and source_id must be provided together."
        )

    source_type = source_type.strip().lower()

    model = SOURCE_MODELS.get(source_type)

    if model is None:
        raise EvidenceValidationError(
            f"Unsupported source type: {source_type}"
        )

    if source_id <= 0:
        raise EvidenceValidationError(
            "Source ID must be greater than zero."
        )

    if db.get(model, source_id) is None:
        raise EvidenceNotFoundError(
            f"{source_type.capitalize()} source with ID {source_id} not found."
        )

    return source_type


def _validate_value(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EvidenceValidationError(
            "Evidence value cannot be empty."
        )

    return value.strip()


# ---------------------------------------------------------
# Audit helper
# ---------------------------------------------------------

def _record_event(
    db: Session,
    *,
    evidence_record_id: int,
    previous_status: str | None,
    new_status: str,
    actor_type: str,
    actor_id: str | None = None,
    notes: str | None = None,
) -> EvidenceVerificationEvent:

    event = EvidenceVerificationEvent(
        evidence_record_id=evidence_record_id,
        previous_status=previous_status,
        new_status=new_status,
        actor_type=actor_type,
        actor_id=actor_id,
        notes=notes,
        created_at=datetime.now(timezone.utc),
    )

    db.add(event)

    return event


# ---------------------------------------------------------
# Create evidence
# ---------------------------------------------------------

def create_evidence(
    db: Session,
    *,
    entity_type: str,
    entity_id: int,
    field_key: str,
    value: str,
    provenance_type: str = "UNKNOWN",
    source_type: str | None = None,
    source_id: int | None = None,
    source_field: str | None = None,
    actor_type: str = "SYSTEM",
    actor_id: str | None = None,
    notes: str | None = None,
) -> EvidenceRecord:

    entity_type = _validate_entity(
        db,
        entity_type,
        entity_id,
    )

    provenance_type = _validate_provenance(
        provenance_type
    )

    actor_type = _validate_actor(actor_type)

    source_type = _validate_source(
        db,
        source_type,
        source_id,
    )

    field_key = field_key.strip()

    if not field_key:
        raise EvidenceValidationError(
            "field_key cannot be empty."
        )

    if len(field_key) > 200:
        raise EvidenceValidationError(
            "field_key cannot exceed 200 characters."
        )

    if source_field is not None and len(source_field) > 200:
        raise EvidenceValidationError(
            "source_field cannot exceed 200 characters."
        )

    value = _validate_value(value)

    try:
        record = EvidenceRecord(
            entity_type=entity_type,
            entity_id=entity_id,
            field_key=field_key,
            value=value,
            provenance_type=provenance_type,
            source_type=source_type,
            source_id=source_id,
            source_field=source_field,
            verification_status="UNVERIFIED",
        )

        db.add(record)
        db.flush()

        # Record the initial state in the audit history.
        _record_event(
            db,
            evidence_record_id=record.id,
            previous_status=None,
            new_status="UNVERIFIED",
            actor_type=actor_type,
            actor_id=actor_id,
            notes=notes or "Evidence record created.",
        )

        db.commit()
        db.refresh(record)

        return record

    except Exception:
        db.rollback()
        raise


# ---------------------------------------------------------
# Retrieve evidence
# ---------------------------------------------------------

def get_evidence(
    db: Session,
    evidence_id: int,
) -> EvidenceRecord:

    record = db.get(EvidenceRecord, evidence_id)

    if record is None:
        raise EvidenceNotFoundError(
            f"Evidence record {evidence_id} not found."
        )

    return record


def list_evidence(
    db: Session,
    *,
    entity_type: str | None = None,
    entity_id: int | None = None,
    field_key: str | None = None,
    verification_status: str | None = None,
) -> list[EvidenceRecord]:

    statement = select(EvidenceRecord)

    if entity_type is not None:
        entity_type = entity_type.strip().lower()

        if entity_type not in ENTITY_MODELS:
            raise EvidenceValidationError(
                f"Unsupported entity type: {entity_type}"
            )

        statement = statement.where(
            EvidenceRecord.entity_type == entity_type
        )

    if entity_id is not None:
        if entity_id <= 0:
            raise EvidenceValidationError(
                "Entity ID must be greater than zero."
            )

        statement = statement.where(
            EvidenceRecord.entity_id == entity_id
        )

    if field_key is not None:
        statement = statement.where(
            EvidenceRecord.field_key == field_key.strip()
        )

    if verification_status is not None:
        verification_status = verification_status.strip().upper()

        if verification_status not in VERIFICATION_STATUSES:
            raise EvidenceValidationError(
                f"Invalid verification status: {verification_status}"
            )

        statement = statement.where(
            EvidenceRecord.verification_status == verification_status
        )

    statement = statement.order_by(
        EvidenceRecord.created_at.desc(),
        EvidenceRecord.id.desc(),
    )

    return list(db.scalars(statement).all())


# ---------------------------------------------------------
# Verify or reject evidence
# ---------------------------------------------------------

def verify_evidence(
    db: Session,
    *,
    evidence_id: int,
    new_status: str,
    actor_type: str = "SYSTEM",
    actor_id: str | None = None,
    notes: str | None = None,
) -> EvidenceRecord:

    record = get_evidence(db, evidence_id)

    new_status = new_status.strip().upper()
    actor_type = _validate_actor(actor_type)

    if new_status not in VERIFICATION_STATUSES:
        raise EvidenceValidationError(
            f"Invalid verification status: {new_status}"
        )

    if new_status == "SUPERSEDED":
        raise EvidenceValidationError(
            "Use supersede_evidence() to supersede a record."
        )

    current_status = record.verification_status

    allowed = ALLOWED_TRANSITIONS.get(
        current_status,
        set(),
    )

    if new_status not in allowed:
        raise InvalidStatusTransitionError(
            f"Cannot change evidence status from "
            f"{current_status} to {new_status}."
        )

    try:
        record.verification_status = new_status

        _record_event(
            db,
            evidence_record_id=record.id,
            previous_status=current_status,
            new_status=new_status,
            actor_type=actor_type,
            actor_id=actor_id,
            notes=notes,
        )

        db.commit()
        db.refresh(record)

        return record

    except Exception:
        db.rollback()
        raise


# ---------------------------------------------------------
# Supersede existing evidence
# ---------------------------------------------------------

def supersede_evidence(
    db: Session,
    *,
    evidence_id: int,
    new_value: str,
    provenance_type: str | None = None,
    source_type: str | None = None,
    source_id: int | None = None,
    source_field: str | None = None,
    actor_type: str = "SYSTEM",
    actor_id: str | None = None,
    notes: str | None = None,
) -> EvidenceRecord:

    old_record = get_evidence(db, evidence_id)

    if old_record.verification_status == "SUPERSEDED":
        raise InvalidStatusTransitionError(
            "This evidence record has already been superseded."
        )

    new_value = _validate_value(new_value)
    actor_type = _validate_actor(actor_type)

    new_provenance = _validate_provenance(
        provenance_type or old_record.provenance_type
    )

    # Preserve existing source metadata unless a replacement
    # source is explicitly supplied.
    new_source_type = (
        source_type if source_type is not None
        else old_record.source_type
    )

    new_source_id = (
        source_id if source_id is not None
        else old_record.source_id
    )

    new_source_type = _validate_source(
        db,
        new_source_type,
        new_source_id,
    )

    new_source_field = (
        source_field if source_field is not None
        else old_record.source_field
    )

    if new_source_field is not None and len(new_source_field) > 200:
        raise EvidenceValidationError(
            "source_field cannot exceed 200 characters."
        )

    previous_status = old_record.verification_status

    try:
        new_record = EvidenceRecord(
            entity_type=old_record.entity_type,
            entity_id=old_record.entity_id,
            field_key=old_record.field_key,
            value=new_value,
            provenance_type=new_provenance,
            source_type=new_source_type,
            source_id=new_source_id,
            source_field=new_source_field,
            verification_status="UNVERIFIED",
        )

        db.add(new_record)
        db.flush()

        # Link the historical record to its replacement.
        old_record.superseded_by_id = new_record.id
        old_record.verification_status = "SUPERSEDED"

        # Audit the old record's status change.
        _record_event(
            db,
            evidence_record_id=old_record.id,
            previous_status=previous_status,
            new_status="SUPERSEDED",
            actor_type=actor_type,
            actor_id=actor_id,
            notes=notes or f"Superseded by evidence record {new_record.id}.",
        )

        # Audit the replacement's initial state.
        _record_event(
            db,
            evidence_record_id=new_record.id,
            previous_status=None,
            new_status="UNVERIFIED",
            actor_type=actor_type,
            actor_id=actor_id,
            notes="Replacement evidence created.",
        )

        db.commit()
        db.refresh(new_record)

        return new_record

    except Exception:
        db.rollback()
        raise


# ---------------------------------------------------------
# Evidence verification history
# ---------------------------------------------------------

def get_evidence_history(
    db: Session,
    evidence_id: int,
) -> list[EvidenceVerificationEvent]:

    # Ensure the evidence record exists.
    get_evidence(db, evidence_id)

    statement = (
        select(EvidenceVerificationEvent)
        .where(
            EvidenceVerificationEvent.evidence_record_id == evidence_id
        )
        .order_by(
            EvidenceVerificationEvent.created_at.asc(),
            EvidenceVerificationEvent.id.asc(),
        )
    )

    return list(db.scalars(statement).all())
