"""
Work-order site-material schemas.

Defines manually entered material requirements, physical
site movements, and calculated material balances.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


MovementType = Literal[
    "received",
    "used",
    "damaged",
    "returned",
]


class WorkOrderSiteMaterialCreate(BaseModel):
    """Create a material requirement for a work order."""

    material_name: str = Field(
        min_length=1,
        max_length=200,
    )

    unit: str = Field(
        min_length=1,
        max_length=40,
    )

    quoted_quantity: Decimal = Field(
        gt=0,
        max_digits=14,
        decimal_places=3,
    )

    @field_validator("material_name", "unit")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("This field cannot be empty.")

        return normalized


class WorkOrderSiteMaterialUpdate(BaseModel):
    """Update a material requirement."""

    material_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )

    unit: str | None = Field(
        default=None,
        min_length=1,
        max_length=40,
    )

    quoted_quantity: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=14,
        decimal_places=3,
    )

    @field_validator("material_name", "unit")
    @classmethod
    def normalize_optional_text(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        normalized = value.strip()

        if not normalized:
            raise ValueError("This field cannot be empty.")

        return normalized


class WorkOrderSiteMaterialMovementCreate(BaseModel):
    """Record one physical material movement at a job site."""

    movement_type: MovementType

    quantity: Decimal = Field(
        gt=0,
        max_digits=14,
        decimal_places=3,
    )

    note: str | None = Field(
        default=None,
        max_length=2000,
    )

    @field_validator("note")
    @classmethod
    def normalize_note(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None


class WorkOrderSiteMaterialMovementResponse(BaseModel):
    """One recorded material movement."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    material_id: uuid.UUID
    recorded_by_user_id: uuid.UUID | None

    movement_type: MovementType
    quantity: Decimal
    note: str | None

    created_at: datetime


class WorkOrderSiteMaterialResponse(BaseModel):
    """Material requirement, calculated balance, and movement history."""

    id: uuid.UUID
    work_order_id: uuid.UUID

    material_name: str
    unit: str
    quoted_quantity: Decimal

    total_received: Decimal
    total_used: Decimal
    total_damaged: Decimal
    total_returned: Decimal

    remaining_quantity: Decimal
    shortage_quantity: Decimal

    is_active: bool
    created_at: datetime
    updated_at: datetime

    movements: list[WorkOrderSiteMaterialMovementResponse]


class WorkOrderSiteMaterialListResponse(BaseModel):
    """List of material requirements for a work order."""

    items: list[WorkOrderSiteMaterialResponse]
    total: int
