"""
Work-order site-material service.

Handles manually recorded material requirements, site movements,
quantity validation, calculated balances, and transaction ownership.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.work_order_site_material import (
    WorkOrderSiteMaterial,
    WorkOrderSiteMaterialMovement,
)
from app.repositories.work_order import WorkOrderRepository
from app.repositories.work_order_site_material import (
    WorkOrderSiteMaterialRepository,
)
from app.schemas.work_order_site_material import (
    WorkOrderSiteMaterialCreate,
    WorkOrderSiteMaterialListResponse,
    WorkOrderSiteMaterialMovementCreate,
    WorkOrderSiteMaterialResponse,
    WorkOrderSiteMaterialUpdate,
)


ZERO = Decimal("0")


class WorkOrderSiteMaterialService:
    """Business logic for materials recorded at work-order sites."""

    def __init__(self, db: Session):
        self.db = db
        self.work_orders = WorkOrderRepository(db)
        self.materials = WorkOrderSiteMaterialRepository(db)

    def _get_work_order_or_404(
        self,
        organization_id: uuid.UUID,
        work_order_id: uuid.UUID,
    ):
        """Retrieve an active work order belonging to the organization."""

        work_order = self.work_orders.get_for_organization(
            organization_id=organization_id,
            work_order_id=work_order_id,
        )

        if work_order is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Work order not found.",
            )

        return work_order

    def _get_material_or_404(
        self,
        organization_id: uuid.UUID,
        work_order_id: uuid.UUID,
        material_id: uuid.UUID,
        *,
        include_inactive: bool = False,
        for_update: bool = False,
    ) -> WorkOrderSiteMaterial:
        """Retrieve a material through its organization-owned work order."""

        material = self.materials.get_for_work_order(
            organization_id=organization_id,
            work_order_id=work_order_id,
            material_id=material_id,
            include_inactive=include_inactive,
            for_update=for_update,
        )

        if material is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Work-order site material not found.",
            )

        return material

    def _build_response(
        self,
        material: WorkOrderSiteMaterial,
    ) -> WorkOrderSiteMaterialResponse:
        """Build a response with balances calculated from the movement ledger."""

        totals = self.materials.get_movement_totals(
            material.id
        )

        received = Decimal(
            str(totals.get("received", ZERO))
        )
        used = Decimal(
            str(totals.get("used", ZERO))
        )
        damaged = Decimal(
            str(totals.get("damaged", ZERO))
        )
        returned = Decimal(
            str(totals.get("returned", ZERO))
        )

        remaining = received - used - damaged - returned
        shortage = max(
            material.quoted_quantity - received,
            ZERO,
        )

        return WorkOrderSiteMaterialResponse(
            id=material.id,
            work_order_id=material.work_order_id,
            material_name=material.material_name,
            unit=material.unit,
            quoted_quantity=material.quoted_quantity,
            total_received=received,
            total_used=used,
            total_damaged=damaged,
            total_returned=returned,
            remaining_quantity=remaining,
            shortage_quantity=shortage,
            is_active=material.is_active,
            created_at=material.created_at,
            updated_at=material.updated_at,
            movements=material.movements,
        )

    def create_material(
        self,
        organization_id: uuid.UUID,
        work_order_id: uuid.UUID,
        payload: WorkOrderSiteMaterialCreate,
    ) -> WorkOrderSiteMaterialResponse:
        """Create a manually entered material requirement."""

        self._get_work_order_or_404(
            organization_id,
            work_order_id,
        )

        material = WorkOrderSiteMaterial(
            work_order_id=work_order_id,
            material_name=payload.material_name,
            unit=payload.unit,
            quoted_quantity=payload.quoted_quantity,
        )

        try:
            created = self.materials.add_material(material)
            self.db.commit()

            loaded = self._get_material_or_404(
                organization_id,
                work_order_id,
                created.id,
            )

            return self._build_response(loaded)

        except IntegrityError as exc:
            self.db.rollback()

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The material requirement could not be saved.",
            ) from exc

    def list_materials(
        self,
        organization_id: uuid.UUID,
        work_order_id: uuid.UUID,
        *,
        include_inactive: bool = False,
    ) -> WorkOrderSiteMaterialListResponse:
        """List material requirements for one work order."""

        self._get_work_order_or_404(
            organization_id,
            work_order_id,
        )

        materials = self.materials.list_for_work_order(
            organization_id=organization_id,
            work_order_id=work_order_id,
            include_inactive=include_inactive,
        )

        return WorkOrderSiteMaterialListResponse(
            items=[
                self._build_response(material)
                for material in materials
            ],
            total=len(materials),
        )

    def get_material(
        self,
        organization_id: uuid.UUID,
        work_order_id: uuid.UUID,
        material_id: uuid.UUID,
        *,
        include_inactive: bool = False,
    ) -> WorkOrderSiteMaterialResponse:
        """Retrieve one material requirement and its movement history."""

        self._get_work_order_or_404(
            organization_id,
            work_order_id,
        )

        material = self._get_material_or_404(
            organization_id,
            work_order_id,
            material_id,
            include_inactive=include_inactive,
        )

        return self._build_response(material)

    def update_material(
        self,
        organization_id: uuid.UUID,
        work_order_id: uuid.UUID,
        material_id: uuid.UUID,
        payload: WorkOrderSiteMaterialUpdate,
    ) -> WorkOrderSiteMaterialResponse:
        """Update a material name, unit, or quoted quantity."""

        self._get_work_order_or_404(
            organization_id,
            work_order_id,
        )

        material = self._get_material_or_404(
            organization_id,
            work_order_id,
            material_id,
            for_update=True,
        )

        update_data = payload.model_dump(
            exclude_unset=True
        )

        if not update_data:
            return self._build_response(material)

        for field_name, field_value in update_data.items():
            if field_value is None:
                self.db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=(
                        f"{field_name.replace('_', ' ').title()} "
                        "cannot be null."
                    ),
                )

            setattr(material, field_name, field_value)

        try:
            self.db.flush()
            self.db.commit()

            loaded = self._get_material_or_404(
                organization_id,
                work_order_id,
                material_id,
            )

            return self._build_response(loaded)

        except IntegrityError as exc:
            self.db.rollback()

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The material requirement could not be updated.",
            ) from exc

    def record_movement(
        self,
        organization_id: uuid.UUID,
        work_order_id: uuid.UUID,
        material_id: uuid.UUID,
        payload: WorkOrderSiteMaterialMovementCreate,
        *,
        actor_user_id: uuid.UUID,
    ) -> WorkOrderSiteMaterialResponse:
        """Record a delivery, usage, damaged quantity, or return."""

        self._get_work_order_or_404(
            organization_id,
            work_order_id,
        )

        try:
            material = self._get_material_or_404(
                organization_id,
                work_order_id,
                material_id,
                for_update=True,
            )

            totals = self.materials.get_movement_totals(
                material.id
            )

            movement_type = payload.movement_type
            quantity = payload.quantity

            if movement_type != "received":
                received = Decimal(
                    str(totals.get("received", ZERO))
                )

                already_allocated = sum(
                    (
                        Decimal(
                            str(totals.get(kind, ZERO))
                        )
                        for kind in (
                            "used",
                            "damaged",
                            "returned",
                        )
                    ),
                    ZERO,
                )

                remaining = received - already_allocated

                if quantity > remaining:
                    quantity_display = format(quantity, "f")
                    if "." in quantity_display:
                        quantity_display = quantity_display.rstrip("0").rstrip(".")

                    remaining_display = format(remaining, "f")
                    if "." in remaining_display:
                        remaining_display = remaining_display.rstrip("0").rstrip(".")
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        detail=(
                            f"Cannot record {quantity_display} {material.unit} "
                            f"as {movement_type}. Only {remaining_display} "
                            f"{material.unit} remain at the site."
                        ),
                    )

            movement = WorkOrderSiteMaterialMovement(
                material_id=material.id,
                recorded_by_user_id=actor_user_id,
                movement_type=movement_type,
                quantity=quantity,
                note=payload.note,
            )

            self.materials.add_movement(movement)
            self.db.commit()

            loaded = self._get_material_or_404(
                organization_id,
                work_order_id,
                material_id,
            )

            return self._build_response(loaded)

        except HTTPException:
            self.db.rollback()
            raise

        except IntegrityError as exc:
            self.db.rollback()

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The material movement could not be recorded.",
            ) from exc

    def deactivate_material(
        self,
        organization_id: uuid.UUID,
        work_order_id: uuid.UUID,
        material_id: uuid.UUID,
    ) -> None:
        """Deactivate a material line without deleting its movement history."""

        self._get_work_order_or_404(
            organization_id,
            work_order_id,
        )

        material = self._get_material_or_404(
            organization_id,
            work_order_id,
            material_id,
        )

        material.is_active = False

        try:
            self.db.flush()
            self.db.commit()

        except IntegrityError as exc:
            self.db.rollback()

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The material requirement could not be deactivated.",
            ) from exc

    def reactivate_material(
        self,
        organization_id: uuid.UUID,
        work_order_id: uuid.UUID,
        material_id: uuid.UUID,
    ) -> WorkOrderSiteMaterialResponse:
        """Reactivate a material line while preserving its movement history."""

        self._get_work_order_or_404(
            organization_id,
            work_order_id,
        )

        material = self._get_material_or_404(
            organization_id,
            work_order_id,
            material_id,
            include_inactive=True,
        )

        material.is_active = True

        try:
            self.db.flush()
            self.db.commit()

            loaded = self._get_material_or_404(
                organization_id,
                work_order_id,
                material_id,
                include_inactive=True,
            )

            return self._build_response(loaded)

        except IntegrityError as exc:
            self.db.rollback()

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The material requirement could not be reactivated.",
            ) from exc
