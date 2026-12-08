"""Add composite indexes for district+hazard_class and district+urgency_score.

Revision ID: d4e8b12a9c01
Revises: ca8fb6b1c71e
Create Date: 2026-12-08 23:35:00.000000
"""
from alembic import op

revision = "d4e8b12a9c01"
down_revision = "1f6d35b58c2a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_cells_district_hazard_class", "cells", ["district_id", "hazard_class"], unique=False)
    op.create_index("ix_habitations_district_urgency", "habitations", ["district_id", "urgency_score"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_habitations_district_urgency", table_name="habitations")
    op.drop_index("ix_cells_district_hazard_class", table_name="cells")
