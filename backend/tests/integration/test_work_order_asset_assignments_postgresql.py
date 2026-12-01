"""
PostgreSQL integration tests for work-order asset assignments.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Protocol

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.asset import Asset
from app.models.work_order import WorkOrder, WorkOrderAssetAssignment
from app.models.work_order_activity import WorkOrderActivity
from app.services.work_order_service import WorkOrderService


class InventoryIntegrationData(Protocol):
    organization_id: uuid.UUID
    actor_user_id: uuid.UUID
    work_order_id: uuid.UUID
    second_work_order_id: uuid.UUID


@pytest.fixture
def asset_assignment_data(
    integration_session_factory: sessionmaker[Session],
    inventory_integration_data: InventoryIntegrationData,
) -> uuid.UUID:
    """Create an active asset for the integration tests."""

    asset_id = uuid.uuid4()

    with integration_session_factory() as db:
        db.add(
            Asset(
                id=asset_id,
                organization_id=inventory_integration_data.organization_id,
                asset_code=f"AST-{uuid.uuid4().hex[:12].upper()}",
                name="Integration Drilling Rig",
                asset_type="equipment",
                status="available",
                is_active=True,
            )
        )
        db.commit()

    return asset_id


def _schedule_work_orders(
    db: Session,
    *,
    first_work_order_id: uuid.UUID,
    second_work_order_id: uuid.UUID,
    first_start: datetime,
    first_end: datetime,
    second_start: datetime,
    second_end: datetime,
) -> None:
    """Set both work orders to scheduled with their planned periods."""

    first = db.get(WorkOrder, first_work_order_id)
    second = db.get(WorkOrder, second_work_order_id)

    assert first is not None
    assert second is not None

    first.status = "scheduled"
    first.scheduled_start = first_start
    first.scheduled_end = first_end

    second.status = "scheduled"
    second.scheduled_start = second_start
    second.scheduled_end = second_end

    db.commit()


def test_overlapping_asset_reservation_is_rejected(
    integration_session_factory: sessionmaker[Session],
    inventory_integration_data: InventoryIntegrationData,
    asset_assignment_data: uuid.UUID,
) -> None:
    """An asset cannot be assigned to overlapping work orders."""

    first_start = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
    first_end = datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc)
    second_start = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    second_end = datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc)

    with integration_session_factory() as db:
        _schedule_work_orders(
            db,
            first_work_order_id=inventory_integration_data.work_order_id,
            second_work_order_id=inventory_integration_data.second_work_order_id,
            first_start=first_start,
            first_end=first_end,
            second_start=second_start,
            second_end=second_end,
        )

        service = WorkOrderService(db)

        service.assign_asset(
            organization_id=inventory_integration_data.organization_id,
            work_order_id=inventory_integration_data.work_order_id,
            asset_id=asset_assignment_data,
            actor_user_id=inventory_integration_data.actor_user_id,
        )

        with pytest.raises(HTTPException) as error:
            service.assign_asset(
                organization_id=inventory_integration_data.organization_id,
                work_order_id=inventory_integration_data.second_work_order_id,
                asset_id=asset_assignment_data,
                actor_user_id=inventory_integration_data.actor_user_id,
            )

        assert error.value.status_code == 409

    with integration_session_factory() as db:
        assignments = db.execute(
            select(WorkOrderAssetAssignment).where(
                WorkOrderAssetAssignment.asset_id == asset_assignment_data,
            )
        ).scalars().all()

        assert len(assignments) == 1
        assert assignments[0].work_order_id == (
            inventory_integration_data.work_order_id
        )


def test_non_overlapping_asset_reservations_are_allowed(
    integration_session_factory: sessionmaker[Session],
    inventory_integration_data: InventoryIntegrationData,
    asset_assignment_data: uuid.UUID,
) -> None:
    """The same asset can be reserved for different periods."""

    with integration_session_factory() as db:
        _schedule_work_orders(
            db,
            first_work_order_id=inventory_integration_data.work_order_id,
            second_work_order_id=inventory_integration_data.second_work_order_id,
            first_start=datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc),
            first_end=datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc),
            second_start=datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc),
            second_end=datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc),
        )

        service = WorkOrderService(db)

        service.assign_asset(
            organization_id=inventory_integration_data.organization_id,
            work_order_id=inventory_integration_data.work_order_id,
            asset_id=asset_assignment_data,
            actor_user_id=inventory_integration_data.actor_user_id,
        )

        service.assign_asset(
            organization_id=inventory_integration_data.organization_id,
            work_order_id=inventory_integration_data.second_work_order_id,
            asset_id=asset_assignment_data,
            actor_user_id=inventory_integration_data.actor_user_id,
        )

    with integration_session_factory() as db:
        assignments = db.execute(
            select(WorkOrderAssetAssignment).where(
                WorkOrderAssetAssignment.asset_id == asset_assignment_data,
            )
        ).scalars().all()

        assert len(assignments) == 2


def test_maintenance_asset_cannot_be_assigned(
    integration_session_factory: sessionmaker[Session],
    inventory_integration_data: InventoryIntegrationData,
    asset_assignment_data: uuid.UUID,
) -> None:
    """Assets in maintenance cannot be assigned to work orders."""

    with integration_session_factory() as db:
        asset = db.get(Asset, asset_assignment_data)
        assert asset is not None

        asset.status = "maintenance"
        db.commit()

    with integration_session_factory() as db:
        service = WorkOrderService(db)

        with pytest.raises(HTTPException) as error:
            service.assign_asset(
                organization_id=inventory_integration_data.organization_id,
                work_order_id=inventory_integration_data.work_order_id,
                asset_id=asset_assignment_data,
                actor_user_id=inventory_integration_data.actor_user_id,
            )

        assert error.value.status_code == 409


def test_asset_assignment_and_removal_record_activity(
    integration_session_factory: sessionmaker[Session],
    inventory_integration_data: InventoryIntegrationData,
    asset_assignment_data: uuid.UUID,
) -> None:
    """Assignment and removal persist their activity entries."""

    with integration_session_factory() as db:
        service = WorkOrderService(db)

        service.assign_asset(
            organization_id=inventory_integration_data.organization_id,
            work_order_id=inventory_integration_data.work_order_id,
            asset_id=asset_assignment_data,
            actor_user_id=inventory_integration_data.actor_user_id,
        )

    with integration_session_factory() as db:
        assigned_activity = db.execute(
            select(WorkOrderActivity).where(
                WorkOrderActivity.work_order_id
                == inventory_integration_data.work_order_id,
                WorkOrderActivity.activity_type == "asset_assigned",
            )
        ).scalar_one()

        assert assigned_activity.actor_user_id == (
            inventory_integration_data.actor_user_id
        )
        assert assigned_activity.details == {
            "asset_id": str(asset_assignment_data),
        }

        service = WorkOrderService(db)

        service.remove_asset(
            organization_id=inventory_integration_data.organization_id,
            work_order_id=inventory_integration_data.work_order_id,
            asset_id=asset_assignment_data,
            actor_user_id=inventory_integration_data.actor_user_id,
        )

    with integration_session_factory() as db:
        remaining_assignment = db.execute(
            select(WorkOrderAssetAssignment).where(
                WorkOrderAssetAssignment.work_order_id
                == inventory_integration_data.work_order_id,
                WorkOrderAssetAssignment.asset_id == asset_assignment_data,
            )
        ).scalar_one_or_none()

        removed_activity = db.execute(
            select(WorkOrderActivity).where(
                WorkOrderActivity.work_order_id
                == inventory_integration_data.work_order_id,
                WorkOrderActivity.activity_type == "asset_removed",
            )
        ).scalar_one()

        assert remaining_assignment is None
        assert removed_activity.actor_user_id == (
            inventory_integration_data.actor_user_id
        )
        assert removed_activity.details == {
            "asset_id": str(asset_assignment_data),
        }
