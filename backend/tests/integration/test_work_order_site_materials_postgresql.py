"""
PostgreSQL integration tests for work-order site-material tracking.
"""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from typing import Protocol

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session, sessionmaker

from app.schemas.work_order_site_material import (
    WorkOrderSiteMaterialCreate,
    WorkOrderSiteMaterialMovementCreate,
    WorkOrderSiteMaterialUpdate,
)
from app.services.work_order_site_material_service import (
    WorkOrderSiteMaterialService,
)


class SiteMaterialIntegrationData(Protocol):
    organization_id: uuid.UUID
    other_organization_id: uuid.UUID
    actor_user_id: uuid.UUID
    work_order_id: uuid.UUID


def _create_material(
    db: Session,
    data: SiteMaterialIntegrationData,
    *,
    quoted_quantity: str = "100.000",
):
    return WorkOrderSiteMaterialService(db).create_material(
        organization_id=data.organization_id,
        work_order_id=data.work_order_id,
        payload=WorkOrderSiteMaterialCreate(
            material_name="Casing pipe",
            unit="length",
            quoted_quantity=Decimal(quoted_quantity),
        ),
    )


def _record_movement(
    db: Session,
    data: SiteMaterialIntegrationData,
    material_id: uuid.UUID,
    movement_type: str,
    quantity: str,
):
    return WorkOrderSiteMaterialService(db).record_movement(
        organization_id=data.organization_id,
        work_order_id=data.work_order_id,
        material_id=material_id,
        payload=WorkOrderSiteMaterialMovementCreate(
            movement_type=movement_type,
            quantity=Decimal(quantity),
        ),
        actor_user_id=data.actor_user_id,
    )


def test_site_material_balances_are_calculated_from_movements(
    integration_session_factory: sessionmaker[Session],
    tenant_integration_data: SiteMaterialIntegrationData,
) -> None:
    """Deliveries, usage, damage, and returns produce correct balances."""

    data = tenant_integration_data

    with integration_session_factory() as db:
        material = _create_material(db, data)
        material_id = material.id

        _record_movement(db, data, material_id, "received", "80.000")
        _record_movement(db, data, material_id, "received", "20.000")
        _record_movement(db, data, material_id, "used", "30.000")
        _record_movement(db, data, material_id, "damaged", "5.000")
        result = _record_movement(
            db, data, material_id, "returned", "10.000"
        )

        assert result.quoted_quantity == Decimal("100.000")
        assert result.total_received == Decimal("100.000")
        assert result.total_used == Decimal("30.000")
        assert result.total_damaged == Decimal("5.000")
        assert result.total_returned == Decimal("10.000")
        assert result.remaining_quantity == Decimal("55.000")
        assert result.shortage_quantity == Decimal("0.000")

        assert len(result.movements) == 5
        assert all(
            movement.recorded_by_user_id == data.actor_user_id
            for movement in result.movements
        )
        assert all(
            movement.created_at is not None
            for movement in result.movements
        )


def test_site_material_shortage_tracks_undelivered_quantity(
    integration_session_factory: sessionmaker[Session],
    tenant_integration_data: SiteMaterialIntegrationData,
) -> None:
    """Shortage is quoted quantity minus actual deliveries, never usage."""

    data = tenant_integration_data

    with integration_session_factory() as db:
        material = _create_material(db, data)
        material_id = material.id

        result = _record_movement(
            db, data, material_id, "received", "60.000"
        )

        assert result.quoted_quantity == Decimal("100.000")
        assert result.total_received == Decimal("60.000")
        assert result.shortage_quantity == Decimal("40.000")
        assert result.remaining_quantity == Decimal("60.000")


def test_site_material_rejects_movements_exceeding_site_balance(
    integration_session_factory: sessionmaker[Session],
    tenant_integration_data: SiteMaterialIntegrationData,
) -> None:
    """Usage, damage, and returns cannot exceed received material."""

    data = tenant_integration_data

    with integration_session_factory() as db:
        material = _create_material(db, data)
        material_id = material.id

        with pytest.raises(HTTPException) as before_delivery:
            _record_movement(
                db, data, material_id, "used", "1.000"
            )

        assert before_delivery.value.status_code == 422

        _record_movement(db, data, material_id, "received", "5.000")
        _record_movement(db, data, material_id, "used", "3.000")

        with pytest.raises(HTTPException) as overdraw:
            _record_movement(
                db, data, material_id, "damaged", "3.000"
            )

        assert overdraw.value.status_code == 422
        assert overdraw.value.detail == (
            "Cannot record 3 length as damaged. "
            "Only 2 length remain at the site."
        )

        result = WorkOrderSiteMaterialService(db).get_material(
            organization_id=data.organization_id,
            work_order_id=data.work_order_id,
            material_id=material_id,
        )

        assert result.total_received == Decimal("5.000")
        assert result.total_used == Decimal("3.000")
        assert result.total_damaged == Decimal("0.000")
        assert result.remaining_quantity == Decimal("2.000")


def test_site_material_is_tenant_scoped(
    integration_session_factory: sessionmaker[Session],
    tenant_integration_data: SiteMaterialIntegrationData,
) -> None:
    """Another organization cannot read or mutate this work-order material."""

    data = tenant_integration_data

    with integration_session_factory() as db:
        material = _create_material(db, data)
        material_id = material.id

    with integration_session_factory() as db:
        service = WorkOrderSiteMaterialService(db)

        with pytest.raises(HTTPException) as read_error:
            service.get_material(
                organization_id=data.other_organization_id,
                work_order_id=data.work_order_id,
                material_id=material_id,
            )

        assert read_error.value.status_code == 404

        with pytest.raises(HTTPException) as list_error:
            service.list_materials(
                organization_id=data.other_organization_id,
                work_order_id=data.work_order_id,
            )

        assert list_error.value.status_code == 404

        with pytest.raises(HTTPException) as update_error:
            service.update_material(
                organization_id=data.other_organization_id,
                work_order_id=data.work_order_id,
                material_id=material_id,
                payload=WorkOrderSiteMaterialUpdate(
                    material_name="Unauthorized overwrite",
                    unit="length",
                    quoted_quantity=Decimal("1.000"),
                ),
            )

        assert update_error.value.status_code == 404

        with pytest.raises(HTTPException) as movement_error:
            service.record_movement(
                organization_id=data.other_organization_id,
                work_order_id=data.work_order_id,
                material_id=material_id,
                payload=WorkOrderSiteMaterialMovementCreate(
                    movement_type="received",
                    quantity=Decimal("50.000"),
                ),
                actor_user_id=data.actor_user_id,
            )

        assert movement_error.value.status_code == 404

    with integration_session_factory() as db:
        original = WorkOrderSiteMaterialService(db).get_material(
            organization_id=data.organization_id,
            work_order_id=data.work_order_id,
            material_id=material_id,
        )

        assert original.material_name == "Casing pipe"
        assert original.total_received == Decimal("0.000")


def test_site_material_deactivation_preserves_movement_history(
    integration_session_factory: sessionmaker[Session],
    tenant_integration_data: SiteMaterialIntegrationData,
) -> None:
    """Deactivation hides a material without deleting its ledger."""

    data = tenant_integration_data

    with integration_session_factory() as db:
        material = _create_material(db, data)
        material_id = material.id

        _record_movement(db, data, material_id, "received", "25.000")

        service = WorkOrderSiteMaterialService(db)
        service.deactivate_material(
            organization_id=data.organization_id,
            work_order_id=data.work_order_id,
            material_id=material_id,
        )

        with pytest.raises(HTTPException) as inactive_error:
            service.get_material(
                organization_id=data.organization_id,
                work_order_id=data.work_order_id,
                material_id=material_id,
            )

        assert inactive_error.value.status_code == 404

        inactive = service.get_material(
            organization_id=data.organization_id,
            work_order_id=data.work_order_id,
            material_id=material_id,
            include_inactive=True,
        )

        assert inactive.is_active is False
        assert inactive.total_received == Decimal("25.000")
        assert len(inactive.movements) == 1

        reactivated = service.reactivate_material(
            organization_id=data.organization_id,
            work_order_id=data.work_order_id,
            material_id=material_id,
        )

        assert reactivated.is_active is True
        assert reactivated.total_received == Decimal("25.000")
        assert len(reactivated.movements) == 1


def test_concurrent_site_material_usage_cannot_overdraw_balance(
    integration_session_factory: sessionmaker[Session],
    tenant_integration_data: SiteMaterialIntegrationData,
) -> None:
    """Concurrent usage entries serialize on the material row lock."""

    data = tenant_integration_data

    with integration_session_factory() as db:
        material = _create_material(db, data)
        material_id = material.id

        _record_movement(db, data, material_id, "received", "10.000")

    barrier = Barrier(2)

    def record_concurrent_usage() -> str | int:
        barrier.wait()

        with integration_session_factory() as db:
            try:
                _record_movement(
                    db, data, material_id, "used", "7.000"
                )
                return "recorded"
            except HTTPException as error:
                return error.status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                lambda _: record_concurrent_usage(),
                range(2),
            )
        )

    assert results.count("recorded") == 1
    assert results.count(422) == 1

    with integration_session_factory() as db:
        result = WorkOrderSiteMaterialService(db).get_material(
            organization_id=data.organization_id,
            work_order_id=data.work_order_id,
            material_id=material_id,
        )

        assert result.total_received == Decimal("10.000")
        assert result.total_used == Decimal("7.000")
        assert result.remaining_quantity == Decimal("3.000")
