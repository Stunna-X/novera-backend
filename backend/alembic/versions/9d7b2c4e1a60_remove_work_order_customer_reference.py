"""Remove customer_reference from work orders.

Revision ID: 9d7b2c4e1a60
Revises: a4c91e72d6b0
"""

from alembic import op


revision = "9d7b2c4e1a60"
down_revision = "a4c91e72d6b0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing work-order customer_reference values are intentionally discarded.
    op.drop_column("work_orders", "customer_reference")


def downgrade() -> None:
    # The original values cannot be recovered after the upgrade.
    raise RuntimeError(
        "This migration is irreversible because work-order "
        "customer_reference values were discarded."
    )
