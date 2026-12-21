"""Regression tests for terminal work-order mutation guards."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.services.work_order_service import WorkOrderService


pytestmark = pytest.mark.unit


@pytest.mark.parametrize("terminal_status", ["completed", "cancelled"])
@pytest.mark.parametrize(
    "operation",
    [
        "assign_workforce",
        "remove_workforce",
        "assign_asset",
        "remove_asset",
        "update_workforce_responsibility",
    ],
)
def test_terminal_work_order_rejects_mutation(
    terminal_status: str,
    operation: str,
) -> None:
    db = MagicMock()
    service = WorkOrderService(db)
    service.work_orders = MagicMock()
    service.activities = MagicMock()

    organization_id = uuid.uuid4()
    work_order_id = uuid.uuid4()
    workforce_profile_id = uuid.uuid4()
    asset_id = uuid.uuid4()
    actor_user_id = uuid.uuid4()

    work_order = SimpleNamespace(
        id=work_order_id,
        status=terminal_status,
    )
    service._get_work_order_or_404 = MagicMock(
        return_value=work_order,
    )

    operations = {
        "assign_workforce": lambda: service.assign_workforce(
            organization_id=organization_id,
            work_order_id=work_order_id,
            workforce_profile_id=workforce_profile_id,
            actor_user_id=actor_user_id,
            responsibility="driller",
        ),
        "remove_workforce": lambda: service.remove_workforce(
            organization_id=organization_id,
            work_order_id=work_order_id,
            workforce_profile_id=workforce_profile_id,
            actor_user_id=actor_user_id,
        ),
        "assign_asset": lambda: service.assign_asset(
            organization_id=organization_id,
            work_order_id=work_order_id,
            asset_id=asset_id,
            actor_user_id=actor_user_id,
        ),
        "remove_asset": lambda: service.remove_asset(
            organization_id=organization_id,
            work_order_id=work_order_id,
            asset_id=asset_id,
            actor_user_id=actor_user_id,
        ),
        "update_workforce_responsibility": (
            lambda: service.update_workforce_responsibility(
                organization_id=organization_id,
                work_order_id=work_order_id,
                workforce_profile_id=workforce_profile_id,
                actor_user_id=actor_user_id,
                responsibility="supervisor",
            )
        ),
    }

    with pytest.raises(HTTPException) as exc_info:
        operations[operation]()

    assert exc_info.value.status_code == 409
    assert exc_info.value.detail == (
        "Completed or cancelled work orders cannot be edited."
    )

    service._get_work_order_or_404.assert_called_once_with(
        organization_id=organization_id,
        work_order_id=work_order_id,
    )

    db.query.assert_not_called()
    service.work_orders.get_workforce_assignment.assert_not_called()
    service.work_orders.add_workforce_assignment.assert_not_called()
    service.work_orders.remove_workforce_assignment.assert_not_called()
    service.work_orders.get_asset_assignment.assert_not_called()
    service.work_orders.add_asset_assignment.assert_not_called()
    service.work_orders.remove_asset_assignment.assert_not_called()
    service.activities.create_activity.assert_not_called()
