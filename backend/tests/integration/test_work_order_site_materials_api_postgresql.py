"""PostgreSQL API tests for work-order site-material tracking."""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func
from sqlalchemy.orm import Session, sessionmaker

from app.database.session import get_db
from app.main import app
from app.models.customer import Customer
from app.models.membership import Membership
from app.models.organization import Organization
from app.models.role import Role
from app.models.user import User
from app.models.work_order import WorkOrder


pytestmark = pytest.mark.integration

PASSWORD = "SiteMaterialsTest!42"


@pytest.fixture
def api_client(
    integration_session_factory: sessionmaker[Session],
) -> Iterator[TestClient]:
    """Provide a TestClient connected to the PostgreSQL test database."""

    def override_get_db() -> Iterator[Session]:
        db = integration_session_factory()

        try:
            yield db
        finally:
            db.close()

    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            yield client
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override


def _bearer(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}


def _register_user(
    client: TestClient,
    *,
    email: str,
    first_name: str,
    last_name: str,
) -> dict[str, object]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "first_name": first_name,
            "last_name": last_name,
            "email": email,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 200, response.text

    payload = response.json()
    assert payload["user"]["email"] == email
    assert payload["access_token"]

    return payload


def _create_organization(
    client: TestClient,
    access_token: str,
    *,
    name: str,
) -> uuid.UUID:
    response = client.post(
        "/api/v1/organizations",
        headers=_bearer(access_token),
        json={
            "name": name,
            "country": "Nigeria",
            "timezone": "Africa/Lagos",
        },
    )

    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["id"])


def _cleanup_records(
    session_factory: sessionmaker[Session],
    *,
    organization_ids: list[uuid.UUID],
    emails: list[str],
) -> None:
    """Remove organizations and users created by this test."""

    with session_factory() as db:
        if organization_ids:
            organizations = (
                db.query(Organization)
                .filter(Organization.id.in_(organization_ids))
                .all()
            )

            for organization in organizations:
                db.delete(organization)

            db.flush()

        users = (
            db.query(User)
            .filter(User.email.in_(emails))
            .all()
        )

        for user in users:
            db.delete(user)

        db.commit()


def test_site_material_api_rbac_validation_and_tenant_isolation(
    api_client: TestClient,
    integration_session_factory: sessionmaker[Session],
) -> None:
    """Verify site-material HTTP behavior across organization roles."""

    token = uuid.uuid4().hex

    owner_email = f"site-material-owner-{token}@tests.novera.app"
    viewer_email = f"site-material-viewer-{token}@tests.novera.app"
    foreign_email = f"site-material-foreign-{token}@tests.novera.app"

    emails = [owner_email, viewer_email, foreign_email]
    organization_ids: list[uuid.UUID] = []

    try:
        owner_auth = _register_user(
            api_client,
            email=owner_email,
            first_name="Material",
            last_name="Owner",
        )
        viewer_auth = _register_user(
            api_client,
            email=viewer_email,
            first_name="Material",
            last_name="Viewer",
        )
        foreign_auth = _register_user(
            api_client,
            email=foreign_email,
            first_name="Foreign",
            last_name="Owner",
        )

        owner_token = str(owner_auth["access_token"])
        viewer_token = str(viewer_auth["access_token"])
        foreign_token = str(foreign_auth["access_token"])

        owner_user_id = uuid.UUID(owner_auth["user"]["id"])

        organization_id = _create_organization(
            api_client,
            owner_token,
            name=f"Site Materials Operations {token[:8]}",
        )
        organization_ids.append(organization_id)

        foreign_organization_id = _create_organization(
            api_client,
            foreign_token,
            name=f"Foreign Materials Operations {token[:8]}",
        )
        organization_ids.append(foreign_organization_id)

        # Create the work order and Viewer membership directly in PostgreSQL.
        work_order_id = uuid.uuid4()

        with integration_session_factory() as db:
            customer = Customer(
                organization_id=organization_id,
                name=f"Site Materials Customer {token[:8]}",
            )
            db.add(customer)
            db.flush()

            work_order = WorkOrder(
                id=work_order_id,
                organization_id=organization_id,
                customer_id=customer.id,
                work_order_number=f"SM-{token[:12]}",
                title="Site materials API test",
                status="draft",
                priority="normal",
            )
            db.add(work_order)

            viewer_user = (
                db.query(User)
                .filter(User.email == viewer_email)
                .one()
            )
            viewer_role = (
                db.query(Role)
                .filter(func.lower(Role.name) == "viewer")
                .one()
            )

            db.add(
                Membership(
                    organization_id=organization_id,
                    user_id=viewer_user.id,
                    role_id=viewer_role.id,
                )
            )
            db.commit()

        base_path = (
            f"/api/v1/organizations/{organization_id}"
            f"/work-orders/{work_order_id}/site-materials"
        )

        # Owner creates a material requirement.
        create_response = api_client.post(
            base_path,
            headers=_bearer(owner_token),
            json={
                "material_name": "  Cement  ",
                "unit": " Bags ",
                "quoted_quantity": "20",
            },
        )

        assert create_response.status_code == 201, create_response.text

        created = create_response.json()
        material_id = uuid.UUID(created["id"])

        assert created["material_name"] == "Cement"
        assert created["unit"] == "Bags"
        assert created["quoted_quantity"] == "20.000"
        assert created["total_received"] in {"0", "0.000"}
        assert created["remaining_quantity"] in {"0", "0.000"}
        assert created["shortage_quantity"] == "20.000"
        assert created["movements"] == []

        material_path = f"{base_path}/{material_id}"

        # Owner records a delivery.
        received_response = api_client.post(
            f"{material_path}/movements",
            headers=_bearer(owner_token),
            json={
                "movement_type": "received",
                "quantity": "20",
                "note": "Initial delivery",
            },
        )

        assert received_response.status_code == 201, received_response.text

        received = received_response.json()
        assert received["total_received"] == "20.000"
        assert received["remaining_quantity"] == "20.000"
        assert received["shortage_quantity"] in {"0", "0.000"}
        assert len(received["movements"]) == 1
        assert (
            received["movements"][0]["recorded_by_user_id"]
            == str(owner_user_id)
        )

        # Owner records usage.
        used_response = api_client.post(
            f"{material_path}/movements",
            headers=_bearer(owner_token),
            json={
                "movement_type": "used",
                "quantity": "6",
            },
        )

        assert used_response.status_code == 201, used_response.text

        used = used_response.json()
        assert used["total_received"] == "20.000"
        assert used["total_used"] == "6.000"
        assert used["remaining_quantity"] == "14.000"
        assert len(used["movements"]) == 2

        # Owner updates the material requirement.
        update_response = api_client.patch(
            material_path,
            headers=_bearer(owner_token),
            json={"quoted_quantity": "25"},
        )

        assert update_response.status_code == 200, update_response.text

        updated = update_response.json()
        assert updated["quoted_quantity"] == "25.000"
        assert updated["shortage_quantity"] == "5.000"
        assert updated["remaining_quantity"] == "14.000"

        # Owner can list and retrieve the material.
        list_response = api_client.get(
            base_path,
            headers=_bearer(owner_token),
        )

        assert list_response.status_code == 200, list_response.text
        assert list_response.json()["total"] == 1
        assert list_response.json()["items"][0]["id"] == str(material_id)

        get_response = api_client.get(
            material_path,
            headers=_bearer(owner_token),
        )

        assert get_response.status_code == 200, get_response.text

        # Viewer can read but cannot mutate site materials.
        viewer_list = api_client.get(
            base_path,
            headers=_bearer(viewer_token),
        )
        assert viewer_list.status_code == 200, viewer_list.text

        viewer_get = api_client.get(
            material_path,
            headers=_bearer(viewer_token),
        )
        assert viewer_get.status_code == 200, viewer_get.text

        viewer_create = api_client.post(
            base_path,
            headers=_bearer(viewer_token),
            json={
                "material_name": "Unauthorized material",
                "unit": "Bags",
                "quoted_quantity": "5",
            },
        )
        assert viewer_create.status_code == 403, viewer_create.text

        viewer_update = api_client.patch(
            material_path,
            headers=_bearer(viewer_token),
            json={"material_name": "Unauthorized update"},
        )
        assert viewer_update.status_code == 403, viewer_update.text

        viewer_movement = api_client.post(
            f"{material_path}/movements",
            headers=_bearer(viewer_token),
            json={
                "movement_type": "received",
                "quantity": "5",
            },
        )
        assert viewer_movement.status_code == 403, viewer_movement.text

        viewer_delete = api_client.delete(
            material_path,
            headers=_bearer(viewer_token),
        )
        assert viewer_delete.status_code == 403, viewer_delete.text

        # A foreign organization owner cannot access this organization's data.
        foreign_list = api_client.get(
            base_path,
            headers=_bearer(foreign_token),
        )
        assert foreign_list.status_code == 404, foreign_list.text

        foreign_get = api_client.get(
            material_path,
            headers=_bearer(foreign_token),
        )
        assert foreign_get.status_code == 404, foreign_get.text

        foreign_update = api_client.patch(
            material_path,
            headers=_bearer(foreign_token),
            json={"material_name": "Foreign overwrite"},
        )
        assert foreign_update.status_code == 404, foreign_update.text

        # Invalid payloads must be rejected by request validation.
        invalid_material = api_client.post(
            base_path,
            headers=_bearer(owner_token),
            json={
                "material_name": "Invalid quantity",
                "unit": "Bags",
                "quoted_quantity": "0",
            },
        )
        assert invalid_material.status_code == 422, invalid_material.text

        invalid_movement_type = api_client.post(
            f"{material_path}/movements",
            headers=_bearer(owner_token),
            json={
                "movement_type": "transferred",
                "quantity": "1",
            },
        )
        assert invalid_movement_type.status_code == 422, (
            invalid_movement_type.text
        )

        invalid_movement_quantity = api_client.post(
            f"{material_path}/movements",
            headers=_bearer(owner_token),
            json={
                "movement_type": "received",
                "quantity": "0",
            },
        )
        assert invalid_movement_quantity.status_code == 422, (
            invalid_movement_quantity.text
        )

        # Deactivation hides the material from normal listing.
        deactivate_response = api_client.delete(
            material_path,
            headers=_bearer(owner_token),
        )
        assert deactivate_response.status_code == 204, (
            deactivate_response.text
        )

        inactive_list = api_client.get(
            base_path,
            headers=_bearer(owner_token),
        )
        assert inactive_list.status_code == 200
        assert inactive_list.json()["total"] == 0

        inactive_get = api_client.get(
            f"{material_path}?include_inactive=true",
            headers=_bearer(owner_token),
        )
        assert inactive_get.status_code == 200, inactive_get.text

        inactive = inactive_get.json()
        assert inactive["is_active"] is False
        assert inactive["total_received"] == "20.000"
        assert inactive["total_used"] == "6.000"
        assert len(inactive["movements"]) == 2

        # Reactivation restores visibility without losing movement history.
        reactivate_response = api_client.patch(
            f"{material_path}/reactivate",
            headers=_bearer(owner_token),
        )
        assert reactivate_response.status_code == 200, (
            reactivate_response.text
        )

        reactivated = reactivate_response.json()
        assert reactivated["is_active"] is True
        assert reactivated["total_received"] == "20.000"
        assert reactivated["total_used"] == "6.000"
        assert reactivated["remaining_quantity"] == "14.000"
        assert len(reactivated["movements"]) == 2

    finally:
        _cleanup_records(
            integration_session_factory,
            organization_ids=organization_ids,
            emails=emails,
        )


