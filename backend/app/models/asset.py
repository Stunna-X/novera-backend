"""
Asset model.

Stores organization-scoped operational assets.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import BaseModel


if TYPE_CHECKING:
    from app.models.organization import Organization


class Asset(BaseModel):
    """
    Operational asset belonging to one organization.

    Each asset has an organization-specific generated code.
    """

    __tablename__ = "assets"

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "asset_code",
            name="uq_assets_organization_asset_code",
        ),
        Index(
            "ix_assets_organization_name",
            "organization_id",
            "name",
        ),
        Index(
            "ix_assets_organization_status",
            "organization_id",
            "status",
        ),
        Index(
            "ix_assets_organization_type",
            "organization_id",
            "asset_type",
        ),
        Index(
            "ix_assets_organization_active",
            "organization_id",
            "is_active",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "organizations.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    asset_code: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(160),
        nullable=False,
    )

    asset_type: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="equipment",
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="available",
        index=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        index=True,
    )

    organization: Mapped["Organization"] = relationship(
        "Organization",
    )

    def __repr__(self) -> str:
        """Return a developer-friendly representation."""

        return (
            f"<Asset "
            f"id={self.id} "
            f"asset_code={self.asset_code!r} "
            f"name={self.name!r} "
            f"organization_id={self.organization_id}>"
        )