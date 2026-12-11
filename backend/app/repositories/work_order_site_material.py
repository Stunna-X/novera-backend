"""
Work-order site-material repository.

Provides organization-scoped persistence and ledger queries
for manually tracked materials at job sites.

Transaction ownership belongs to the service layer.
Repository write methods flush but never commit.
"""

from __future__ import annotations

import uuid

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.work_order import WorkOrder
from app.models.work_order_site_material import (
    WorkOrderSiteMaterial,
    WorkOrderSiteMaterialMovement,
)


class WorkOrderSiteMaterialRepository:
    """Persistence operations for work-order site materials."""

    def __init__(self, db: Session):
        self.db = db

    def get_for_work_order(
        self,
        organization_id: uuid.UUID,
        work_order_id: uuid.UUID,
        material_id: uuid.UUID,
        *,
        include_inactive: bool = False,
        for_update: bool = False,
    ) -> WorkOrderSiteMaterial | None:
        """Retrieve one material through its organization-owned job."""

        query = (
            self.db.query(WorkOrderSiteMaterial)
            .join(
                WorkOrder,
                WorkOrder.id
                == WorkOrderSiteMaterial.work_order_id,
            )
            .filter(
                WorkOrder.organization_id == organization_id,
                WorkOrder.id == work_order_id,
                WorkOrderSiteMaterial.id == material_id,
            )
            .populate_existing()
        )

        if not include_inactive:
            query = query.filter(
                WorkOrder.is_active.is_(True),
                WorkOrderSiteMaterial.is_active.is_(True),
            )

        if for_update:
            query = query.with_for_update(
                of=WorkOrderSiteMaterial
            )

        return query.first()

    def list_for_work_order(
        self,
        organization_id: uuid.UUID,
        work_order_id: uuid.UUID,
        *,
        include_inactive: bool = False,
    ) -> list[WorkOrderSiteMaterial]:
        """List material lines belonging to one organization-owned job."""

        query = (
            self.db.query(WorkOrderSiteMaterial)
            .join(
                WorkOrder,
                WorkOrder.id
                == WorkOrderSiteMaterial.work_order_id,
            )
            .filter(
                WorkOrder.organization_id == organization_id,
                WorkOrder.id == work_order_id,
                WorkOrder.is_active.is_(True),
            )
        )

        if not include_inactive:
            query = query.filter(
                WorkOrderSiteMaterial.is_active.is_(True)
            )

        return (
            query.order_by(
                WorkOrderSiteMaterial.created_at.asc(),
                WorkOrderSiteMaterial.id.asc(),
            )
            .all()
        )

    def add_material(
        self,
        material: WorkOrderSiteMaterial,
    ) -> WorkOrderSiteMaterial:
        """Add a material line to the current transaction."""

        self.db.add(material)
        self.db.flush()
        return material

    def add_movement(
        self,
        movement: WorkOrderSiteMaterialMovement,
    ) -> WorkOrderSiteMaterialMovement:
        """Append a movement to the current transaction."""

        self.db.add(movement)
        self.db.flush()
        return movement

    def get_movement_totals(
        self,
        material_id: uuid.UUID,
    ) -> dict[str, object]:
        """Aggregate quantities by movement type."""

        rows = (
            self.db.query(
                WorkOrderSiteMaterialMovement.movement_type,
                func.coalesce(
                    func.sum(
                        WorkOrderSiteMaterialMovement.quantity
                    ),
                    0,
                ),
            )
            .filter(
                WorkOrderSiteMaterialMovement.material_id
                == material_id
            )
            .group_by(
                WorkOrderSiteMaterialMovement.movement_type
            )
            .all()
        )

        return {
            movement_type: quantity
            for movement_type, quantity in rows
        }

    def list_movements(
        self,
        material_id: uuid.UUID,
    ) -> list[WorkOrderSiteMaterialMovement]:
        """Return the immutable movement history in recording order."""

        return (
            self.db.query(WorkOrderSiteMaterialMovement)
            .filter(
                WorkOrderSiteMaterialMovement.material_id
                == material_id
            )
            .order_by(
                WorkOrderSiteMaterialMovement.created_at.asc(),
                WorkOrderSiteMaterialMovement.id.asc(),
            )
            .all()
        )
