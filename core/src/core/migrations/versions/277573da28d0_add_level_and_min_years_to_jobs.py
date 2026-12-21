"""add level and min_years to jobs

Revision ID: 277573da28d0
Revises: e8c9085cb770
Create Date: 2026-12-21 17:57:28.099755

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "277573da28d0"
down_revision: str | Sequence[str] | None = "e8c9085cb770"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("level", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("min_years", sa.Float(), nullable=True))
    # Autogenerate doesn't pick up check constraints.
    op.create_check_constraint(
        op.f("ck_jobs_level"),
        "jobs",
        "level IN ('intern', 'new_grad', 'junior', 'mid', 'senior', 'staff_plus')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_jobs_level"), "jobs", type_="check")
    op.drop_column("jobs", "min_years")
    op.drop_column("jobs", "level")
