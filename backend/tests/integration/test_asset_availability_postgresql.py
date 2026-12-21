from __future__ import annotations

import uuid

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.models.asset import Asset
from app.models.work_order import (
    WorkOrder,
    WorkOrderAssetAssignment,
)
from app.repositories.asset import AssetRepository


def test_available_assets_exclude_open_work_order_assignments(
    integration_session_factory: sessionmaker[Session],
    tenant_integration_data,
) -> None:
    """Open assignments reserve assets and remain tenant-scoped."""

    token = uuid.uuid4().hex[:12]

    with integration_session_factory() as db:
        assigned_asset = Asset(
            organization_id=tenant_integration_data.organization_id,
            asset_code=f"RES-{token}",
            name="Reserved Rig",
            asset_type="equipment",
            status="available",
            is_active=True,
        )
        available_asset = Asset(
            organization_id=tenant_integration_data.organization_id,
            asset_code=f"FREE-{token}",
            name="Available Rig",
            asset_type="equipment",
            status="available",
            is_active=True,
        )
        foreign_asset = Asset(
            organization_id=tenant_integration_data.other_organization_id,
            asset_code=f"FOREIGN-{token}",
            name="Foreign Rig",
            asset_type="equipment",
            status="available",
            is_active=True,
        )

        db.add_all(
            [assigned_asset, available_asset, foreign_asset]
        )
        db.flush()

        db.add(
            WorkOrderAssetAssignment(
                work_order_id=tenant_integration_data.work_order_id,
                asset_id=assigned_asset.id,
            )
        )
        db.commit()

        repository = AssetRepository(db)

        available_assets = repository.list_for_organization(
            tenant_integration_data.organization_id,
            available_only=True,
        )
        available_asset_ids = {asset.id for asset in available_assets}

        assert available_asset_ids == {available_asset.id}
        assert repository.count_for_organization(
            tenant_integration_data.organization_id,
            available_only=True,
        ) == 1


@pytest.mark.parametrize(
    ("status", "is_active"),
    [
        ("completed", True),
        ("cancelled", True),
        ("draft", False),
    ],
)
def test_terminal_or_inactive_work_orders_do_not_reserve_assets(
    integration_session_factory: sessionmaker[Session],
    tenant_integration_data,
    status: str,
    is_active: bool,
) -> None:
    """Only active work orders in open statuses reserve assets."""

    token = uuid.uuid4().hex[:12]

    with integration_session_factory() as db:
        work_order = db.get(
            WorkOrder,
            tenant_integration_data.work_order_id,
        )
        assert work_order is not None

        work_order.status = status
        work_order.is_active = is_active

        asset = Asset(
            organization_id=tenant_integration_data.organization_id,
            asset_code=f"RELEASED-{token}",
            name="Released Rig",
            asset_type="equipment",
            status="available",
            is_active=True,
        )
        db.add(asset)
        db.flush()

        db.add(
            WorkOrderAssetAssignment(
                work_order_id=work_order.id,
                asset_id=asset.id,
            )
        )
        db.commit()

        repository = AssetRepository(db)

        available_assets = repository.list_for_organization(
            tenant_integration_data.organization_id,
            available_only=True,
        )
        available_asset_ids = {item.id for item in available_assets}

        assert asset.id in available_asset_ids
        assert repository.count_for_organization(
            tenant_integration_data.organization_id,
            available_only=True,
        ) == 1
