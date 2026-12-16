"""
PostgreSQL integration tests for dashboard workforce analytics.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Protocol

from sqlalchemy.orm import Session, sessionmaker

from app.models.work_order import WorkOrder, WorkOrderWorkforceAssignment
from app.models.workforce_profile import WorkforceProfile
from app.services.dashboard_service import DashboardService


class TenantIntegrationData(Protocol):
    organization_id: uuid.UUID
    other_organization_id: uuid.UUID
    work_order_id: uuid.UUID
    second_work_order_id: uuid.UUID


def test_team_dashboard_counts_assignments_and_isolates_organization(
    integration_session_factory: sessionmaker[Session],
    tenant_integration_data: TenantIntegrationData,
) -> None:
    """Count active and available profiles using organization-scoped assignments."""

    open_profile_id = uuid.uuid4()
    completed_profile_id = uuid.uuid4()
    available_profile_id = uuid.uuid4()
    leave_profile_id = uuid.uuid4()
    inactive_profile_id = uuid.uuid4()
    other_tenant_profile_id = uuid.uuid4()

    with integration_session_factory() as db:
        profiles = [
            WorkforceProfile(
                id=open_profile_id,
                organization_id=tenant_integration_data.organization_id,
                full_name="Assigned Open Technician",
            ),
            WorkforceProfile(
                id=completed_profile_id,
                organization_id=tenant_integration_data.organization_id,
                full_name="Completed Job Technician",
            ),
            WorkforceProfile(
                id=available_profile_id,
                organization_id=tenant_integration_data.organization_id,
                full_name="Available Technician",
            ),
            WorkforceProfile(
                id=leave_profile_id,
                organization_id=tenant_integration_data.organization_id,
                full_name="Technician On Leave",
                status="on_leave",
            ),
            WorkforceProfile(
                id=inactive_profile_id,
                organization_id=tenant_integration_data.organization_id,
                full_name="Inactive Technician",
                is_active=False,
            ),
            WorkforceProfile(
                id=other_tenant_profile_id,
                organization_id=tenant_integration_data.other_organization_id,
                full_name="Other Tenant Technician",
            ),
        ]

        assignments = [
            WorkOrderWorkforceAssignment(
                id=uuid.uuid4(),
                work_order_id=tenant_integration_data.work_order_id,
                workforce_profile_id=open_profile_id,
                responsibility="technician",
            ),
            WorkOrderWorkforceAssignment(
                id=uuid.uuid4(),
                work_order_id=tenant_integration_data.second_work_order_id,
                workforce_profile_id=completed_profile_id,
                responsibility="technician",
            ),
        ]

        completed_work_order = db.get(
            WorkOrder,
            tenant_integration_data.second_work_order_id,
        )
        assert completed_work_order is not None

        completed_work_order.status = "completed"
        completed_work_order.actual_end = datetime.now(timezone.utc)

        db.add_all([*profiles, *assignments])
        db.commit()

        response = DashboardService(db).get_team(
            tenant_integration_data.organization_id,
            limit=100,
        )

        assert response.organization_id == tenant_integration_data.organization_id

        # Only active profiles with status="active" are counted.
        assert response.active_workforce_count == 3

        # The open assignment makes one profile unavailable.
        # Completed and unassigned profiles remain available.
        assert response.available_workforce_count == 2

        members = {
            member.workforce_profile_id: member
            for member in response.workforce
        }

        assert open_profile_id in members
        assert completed_profile_id in members
        assert available_profile_id in members

        # Profiles with is_active=False are not displayed.
        assert inactive_profile_id not in members

        # Other-organization profiles must never appear.
        assert other_tenant_profile_id not in members

        assert members[open_profile_id].open_assignment_count == 1
        assert members[open_profile_id].completed_assignment_count == 0

        assert members[completed_profile_id].open_assignment_count == 0
        assert members[completed_profile_id].completed_assignment_count == 1

        assert members[available_profile_id].open_assignment_count == 0
        assert members[available_profile_id].completed_assignment_count == 0

        # A non-active status is excluded from the active count,
        # even though the profile remains in the displayed profile list.
        assert leave_profile_id in members
        assert members[leave_profile_id].status == "on_leave"


def test_team_dashboard_availability_is_independent_of_display_limit(
    integration_session_factory: sessionmaker[Session],
    tenant_integration_data: TenantIntegrationData,
) -> None:
    """The display limit must not reduce organization-wide workforce totals."""

    assigned_profile_id = uuid.uuid4()
    available_profile_ids = [uuid.uuid4(), uuid.uuid4()]

    with integration_session_factory() as db:
        profiles = [
            WorkforceProfile(
                id=assigned_profile_id,
                organization_id=tenant_integration_data.organization_id,
                full_name="A Assigned Technician",
            ),
            WorkforceProfile(
                id=available_profile_ids[0],
                organization_id=tenant_integration_data.organization_id,
                full_name="B Available Technician",
            ),
            WorkforceProfile(
                id=available_profile_ids[1],
                organization_id=tenant_integration_data.organization_id,
                full_name="C Available Technician",
            ),
        ]

        assignment = WorkOrderWorkforceAssignment(
            id=uuid.uuid4(),
            work_order_id=tenant_integration_data.work_order_id,
            workforce_profile_id=assigned_profile_id,
            responsibility="technician",
        )

        db.add_all([*profiles, assignment])
        db.commit()

        response = DashboardService(db).get_team(
            tenant_integration_data.organization_id,
            limit=1,
        )

        assert len(response.workforce) == 1
        assert response.workforce[0].workforce_profile_id == assigned_profile_id

        # These totals cover the organization, not just the displayed row.
        assert response.active_workforce_count == 3
        assert response.available_workforce_count == 2
