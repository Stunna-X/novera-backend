"""
Work-order site material tracking.

Stores quoted material requirements and an immutable ledger
of quantities received, used, damaged, and returned at a job site.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import BaseModel


if TYPE_CHECKING:
    from app.models.user import User
    from app.models.work_order import WorkOrder


class WorkOrderSiteMaterial(BaseModel):
    """A manually recorded material requirement for a work order."""

    __tablename__ = "work_order_site_materials"

    __table_args__ = (
        CheckConstraint(
            "quoted_quantity > 0",
            name="quoted_quantity_positive",
        ),
        Index(
            "ix_work_order_site_materials_work_order_active",
            "work_order_id",
            "is_active",
        ),
    )

    work_order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("work_orders.id", ondelete="CASCADE"),
        nullable=False,
    )

    material_name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    unit: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )

    quoted_quantity: Mapped[Decimal] = mapped_column(
        Numeric(precision=14, scale=3),
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    work_order: Mapped["WorkOrder"] = relationship(
        "WorkOrder",
        back_populates="site_materials",
    )

    movements: Mapped[list["WorkOrderSiteMaterialMovement"]] = relationship(
        "WorkOrderSiteMaterialMovement",
        back_populates="material",
        cascade="all, delete-orphan",
        order_by="WorkOrderSiteMaterialMovement.created_at, WorkOrderSiteMaterialMovement.id",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return (
            f"<WorkOrderSiteMaterial "
            f"id={self.id} "
            f"work_order_id={self.work_order_id} "
            f"material_name={self.material_name!r}>"
        )


class WorkOrderSiteMaterialMovement(BaseModel):
    """One recorded physical movement of material at a job site."""

    __tablename__ = "work_order_site_material_movements"

    __table_args__ = (
        CheckConstraint(
            "quantity > 0",
            name="quantity_positive",
        ),
        CheckConstraint(
            """
            movement_type IN (
                'received',
                'used',
                'damaged',
                'returned'
            )
            """,
            name="movement_type_valid",
        ),
        Index(
            "ix_work_order_site_material_movements_material_created",
            "material_id",
            "created_at",
        ),
    )

    material_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "work_order_site_materials.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    recorded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    movement_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    quantity: Mapped[Decimal] = mapped_column(
        Numeric(precision=14, scale=3),
        nullable=False,
    )

    note: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    material: Mapped["WorkOrderSiteMaterial"] = relationship(
        "WorkOrderSiteMaterial",
        back_populates="movements",
    )

    recorded_by: Mapped["User | None"] = relationship(
        "User",
        foreign_keys=[recorded_by_user_id],
        lazy="joined",
    )

    def __repr__(self) -> str:
        return (
            f"<WorkOrderSiteMaterialMovement "
            f"id={self.id} "
            f"material_id={self.material_id} "
            f"type={self.movement_type!r} "
            f"quantity={self.quantity}>"
        )
