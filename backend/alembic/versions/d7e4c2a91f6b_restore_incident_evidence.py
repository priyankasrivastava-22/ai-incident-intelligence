"""restore incident_evidence table removed by a previous migration

Revision ID: d7e4c2a91f6b
Revises: 50ca0aabc9f2
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "d7e4c2a91f6b"
down_revision: Union[str, Sequence[str], None] = "50ca0aabc9f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Restore incident_evidence if a previous migration removed it."""

    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("incident_evidence"):
        op.create_table(
            "incident_evidence",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("incident_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("normalized_evidence_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column(
                "relationship_type",
                sa.String(length=50),
                server_default=sa.text("'supporting'"),
                nullable=False,
            ),
            sa.Column(
                "linked_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["incident_id"],
                ["incidents.id"],
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["normalized_evidence_id"],
                ["normalized_evidence.id"],
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "incident_id",
                "normalized_evidence_id",
                name="uq_incident_evidence",
            ),
        )

        op.create_index(
            "ix_incident_evidence_incident_id",
            "incident_evidence",
            ["incident_id"],
            unique=False,
        )
        op.create_index(
            "ix_incident_evidence_linked_at",
            "incident_evidence",
            ["linked_at"],
            unique=False,
        )
        op.create_index(
            "ix_incident_evidence_normalized_evidence_id",
            "incident_evidence",
            ["normalized_evidence_id"],
            unique=False,
        )
        op.create_index(
            "ix_incident_evidence_relationship_type",
            "incident_evidence",
            ["relationship_type"],
            unique=False,
        )


def downgrade() -> None:
    """Keep the table intact to prevent accidental evidence data loss."""

    pass
