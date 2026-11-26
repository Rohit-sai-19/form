from datetime import datetime, timezone

from sqlalchemy import (
    String,
    Text,
    DateTime,
    ForeignKey,
    Integer,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class EvidenceRecord(Base):
    __tablename__ = "evidence_records"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    # Entity this evidence describes.
    # Examples: profile, founder, company.
    entity_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )

    entity_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
    )

    # Canonical field represented by this evidence.
    field_key: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        index=True,
    )

    # Store the value as text to support different data types.
    value: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # Where the information originally came from.
    provenance_type: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="UNKNOWN",
    )

    # Original source reference. These are intentionally generic
    # because a source may be a profile, founder, company, or document.
    source_type: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    source_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    source_field: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    # Current verification state.
    verification_status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="UNVERIFIED",
        index=True,
    )

    # Self-reference: points to the newer evidence that replaces this one.
    superseded_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("evidence_records.id"),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
    )

    __table_args__ = (
        Index(
            "ix_evidence_entity_field",
            "entity_type",
            "entity_id",
            "field_key",
        ),
    )


class EvidenceVerificationEvent(Base):
    __tablename__ = "evidence_verification_events"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    evidence_record_id: Mapped[int] = mapped_column(
        ForeignKey("evidence_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    previous_status: Mapped[str | None] = mapped_column(
        String(40),
        nullable=True,
    )

    new_status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )

    actor_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="SYSTEM",
    )

    actor_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )
