"""simplify operational asset fields

Revision ID: 7d4c2a91b6e8
Revises: 623f1aee9c5f
Create Date: 2026-11-30
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7d4c2a91b6e8"
down_revision: Union[str, Sequence[str], None] = "623f1aee9c5f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Remove obsolete asset details and normalize operational statuses."""

    # Preserve records while converting legacy statuses.
    op.execute(
        """
        UPDATE assets
        SET is_active = FALSE,
            status = 'available'
        WHERE status = 'retired'
        """
    )

    op.execute(
        """
        UPDATE assets
        SET status = 'maintenance'
        WHERE status = 'unavailable'
        """
    )

    # Remove the uniqueness constraint before dropping serial_number.
    op.drop_constraint(
        "uq_assets_organization_serial_number",
        "assets",
        type_="unique",
    )

    # Remove fields no longer part of the asset record.
    for column in (
        "category",
        "manufacturer",
        "model_number",
        "serial_number",
        "registration_number",
        "year_of_manufacture",
        "purchase_date",
        "purchase_cost",
        "condition",
        "location",
        "last_service_date",
        "next_service_date",
        "notes",
    ):
        op.drop_column("assets", column)


def downgrade() -> None:
    """Restore removed columns structurally.

    Values removed during upgrade cannot be recovered. Previously retired
    and unavailable statuses are not distinguishable after normalization.
    """

    op.add_column(
        "assets",
        sa.Column("category", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "assets",
        sa.Column("manufacturer", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "assets",
        sa.Column("model_number", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "assets",
        sa.Column("serial_number", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "assets",
        sa.Column("registration_number", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "assets",
        sa.Column("year_of_manufacture", sa.Integer(), nullable=True),
    )
    op.add_column(
        "assets",
        sa.Column("purchase_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "assets",
        sa.Column(
            "purchase_cost",
            sa.Numeric(precision=14, scale=2),
            nullable=True,
        ),
    )
    op.add_column(
        "assets",
        sa.Column(
            "condition",
            sa.String(length=30),
            nullable=False,
            server_default="good",
        ),
    )
    op.add_column(
        "assets",
        sa.Column("location", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "assets",
        sa.Column("last_service_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "assets",
        sa.Column("next_service_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "assets",
        sa.Column("notes", sa.Text(), nullable=True),
    )

    op.alter_column(
        "assets",
        "condition",
        existing_type=sa.String(length=30),
        server_default=None,
    )

    op.create_unique_constraint(
        "uq_assets_organization_serial_number",
        "assets",
        ["organization_id", "serial_number"],
    )
