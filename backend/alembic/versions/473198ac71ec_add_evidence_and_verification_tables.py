
"""add evidence and verification tables

Revision ID: 473198ac71ec
Revises: e451c1c40574
"""

from alembic import op
import sqlalchemy as sa


revision = "473198ac71ec"
down_revision = "e451c1c40574"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "evidence_records",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("entity_type", sa.String(length=50), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("field_key", sa.String(length=200), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("provenance_type", sa.String(length=40), nullable=False),
        sa.Column("source_type", sa.String(length=50), nullable=True),
        sa.Column("source_id", sa.Integer(), nullable=True),
        sa.Column("source_field", sa.String(length=200), nullable=True),
        sa.Column("verification_status", sa.String(length=40), nullable=False),
        sa.Column("superseded_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["superseded_by_id"],
            ["evidence_records.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_evidence_records_id",
        "evidence_records",
        ["id"],
    )
    op.create_index(
        "ix_evidence_records_entity_type",
        "evidence_records",
        ["entity_type"],
    )
    op.create_index(
        "ix_evidence_records_entity_id",
        "evidence_records",
        ["entity_id"],
    )
    op.create_index(
        "ix_evidence_records_field_key",
        "evidence_records",
        ["field_key"],
    )
    op.create_index(
        "ix_evidence_records_verification_status",
        "evidence_records",
        ["verification_status"],
    )
    op.create_index(
        "ix_evidence_entity_field",
        "evidence_records",
        ["entity_type", "entity_id", "field_key"],
    )

    op.create_table(
        "evidence_verification_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("evidence_record_id", sa.Integer(), nullable=False),
        sa.Column("previous_status", sa.String(length=40), nullable=True),
        sa.Column("new_status", sa.String(length=40), nullable=False),
        sa.Column("actor_type", sa.String(length=30), nullable=False),
        sa.Column("actor_id", sa.String(length=100), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["evidence_record_id"],
            ["evidence_records.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_evidence_verification_events_id",
        "evidence_verification_events",
        ["id"],
    )
    op.create_index(
        "ix_evidence_verification_events_evidence_record_id",
        "evidence_verification_events",
        ["evidence_record_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_evidence_verification_events_evidence_record_id",
        table_name="evidence_verification_events",
    )
    op.drop_index(
        "ix_evidence_verification_events_id",
        table_name="evidence_verification_events",
    )
    op.drop_table("evidence_verification_events")

    op.drop_index(
        "ix_evidence_entity_field",
        table_name="evidence_records",
    )
    op.drop_index(
        "ix_evidence_records_verification_status",
        table_name="evidence_records",
    )
    op.drop_index(
        "ix_evidence_records_field_key",
        table_name="evidence_records",
    )
    op.drop_index(
        "ix_evidence_records_entity_id",
        table_name="evidence_records",
    )
    op.drop_index(
        "ix_evidence_records_entity_type",
        table_name="evidence_records",
    )
    op.drop_index(
        "ix_evidence_records_id",
        table_name="evidence_records",
    )
    op.drop_table("evidence_records")
