"""PostgreSQL integration tests for customer-facing work-order PDFs."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from collections.abc import Iterator
from decimal import Decimal
from typing import Protocol

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from reportlab.platypus import Paragraph, Table
from sqlalchemy.orm import Session, sessionmaker

from app.database.session import get_db
from app.main import app
from app.models.customer import Customer
from app.models.organization import Organization
from app.models.user import User
from app.models.work_order_closeout import WorkOrderCloseout
from app.models.work_order_note import WorkOrderNote
from app.models.work_order import WorkOrder
from app.schemas.work_order_site_material import (
    WorkOrderSiteMaterialCreate,
    WorkOrderSiteMaterialMovementCreate,
)
from app.services.document_pdf_service import DocumentPDFService
from app.services.work_order_site_material_service import (
    WorkOrderSiteMaterialService,
)


pytestmark = pytest.mark.integration

REPORT_API_PASSWORD = "WorkOrderReportTest!42"


class ReportIntegrationData(Protocol):
    organization_id: uuid.UUID
    other_organization_id: uuid.UUID
    actor_user_id: uuid.UUID
    work_order_id: uuid.UUID


def _build_report(
    db: Session,
    data: ReportIntegrationData,
) -> tuple[bytes, str]:
    return DocumentPDFService(db).build_work_order_report_pdf(
        organization_id=data.organization_id,
        work_order_id=data.work_order_id,
    )


def _flowable_text(items: list[object]) -> str:
    """Collect visible text from ReportLab paragraphs and tables."""

    parts: list[str] = []

    def visit(value: object) -> None:
        if isinstance(value, Paragraph):
            parts.append(value.getPlainText())
        elif isinstance(value, Table):
            for row in value._cellvalues:
                for cell in row:
                    if isinstance(cell, (list, tuple)):
                        for nested in cell:
                            visit(nested)
                    else:
                        visit(cell)

    for item in items:
        visit(item)

    return "\n".join(parts)


def test_work_order_report_generates_pdf_without_closeout(
    integration_session_factory: sessionmaker[Session],
    tenant_integration_data: ReportIntegrationData,
) -> None:
    """An active work order can produce a PDF before closeout."""

    data = tenant_integration_data

    with integration_session_factory() as db:
        work_order = (
            db.query(WorkOrder)
            .filter(WorkOrder.id == data.work_order_id)
            .one()
        )
        work_order_number = work_order.work_order_number
        pdf_bytes, filename = _build_report(db, data)

    assert pdf_bytes.startswith(b"%PDF")
    assert filename == f"job-report-{work_order_number}.pdf"
    assert len(pdf_bytes) > 500


def test_work_order_report_rejects_foreign_and_inactive_jobs(
    integration_session_factory: sessionmaker[Session],
    tenant_integration_data: ReportIntegrationData,
) -> None:
    """Foreign-tenant and inactive work orders are not reportable."""

    data = tenant_integration_data

    with integration_session_factory() as db:
        with pytest.raises(HTTPException) as foreign_error:
            _build_report_for_scope(
                db,
                organization_id=data.other_organization_id,
                work_order_id=data.work_order_id,
            )

        assert foreign_error.value.status_code == 404

    with integration_session_factory() as db:
        work_order = (
            db.query(WorkOrder)
            .filter(WorkOrder.id == data.work_order_id)
            .one()
        )
        work_order.is_active = False
        db.commit()

    with integration_session_factory() as db:
        with pytest.raises(HTTPException) as inactive_error:
            _build_report(db, data)

        assert inactive_error.value.status_code == 404


def _build_report_for_scope(
    db: Session,
    *,
    organization_id: uuid.UUID,
    work_order_id: uuid.UUID,
) -> tuple[bytes, str]:
    return DocumentPDFService(db).build_work_order_report_pdf(
        organization_id=organization_id,
        work_order_id=work_order_id,
    )


def test_work_order_report_includes_customer_content_and_excludes_internal_data(
    integration_session_factory: sessionmaker[Session],
    tenant_integration_data: ReportIntegrationData,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The report includes customer information but excludes internal notes."""

    data = tenant_integration_data
    captured: dict[str, object] = {}

    def capture_story(
        service: DocumentPDFService,
        story: list[object],
    ) -> bytes:
        captured["story"] = story
        return b"%PDF-test-report"

    monkeypatch.setattr(
        DocumentPDFService,
        "_build_pdf",
        capture_story,
    )

    with integration_session_factory() as db:
        db.add_all(
            [
                WorkOrderCloseout(
                    organization_id=data.organization_id,
                    work_order_id=data.work_order_id,
                    created_by_user_id=data.actor_user_id,
                    completion_summary="Borehole inspection completed.",
                    work_performed="Inspected casing and pump assembly.",
                    materials_used="4 Bags of cement.",
                    customer_notes="Customer was present at handover.",
                    customer_feedback="Work completed satisfactorily.",
                    customer_rating=5,
                    internal_notes="PRIVATE INTERNAL NOTE - DO NOT SHOW",
                    rejection_reason="PRIVATE REJECTION REASON - DO NOT SHOW",
                    customer_phone="PRIVATE CUSTOMER PHONE",
                ),
                WorkOrderNote(
                    work_order_id=data.work_order_id,
                    author_user_id=data.actor_user_id,
                    note_type="note",
                    visibility="customer",
                    body="Customer-visible update: site inspection completed.",
                ),
                WorkOrderNote(
                    work_order_id=data.work_order_id,
                    author_user_id=data.actor_user_id,
                    note_type="note",
                    visibility="internal",
                    body="PRIVATE INTERNAL NOTE BODY - DO NOT SHOW",
                ),
            ]
        )
        db.commit()

        materials = WorkOrderSiteMaterialService(db)
        material = materials.create_material(
            organization_id=data.organization_id,
            work_order_id=data.work_order_id,
            payload=WorkOrderSiteMaterialCreate(
                material_name="Cement",
                unit="Bags",
                quoted_quantity=Decimal("20.000"),
            ),
        )

        for movement_type, quantity in (
            ("received", "10.000"),
            ("used", "4.000"),
            ("damaged", "1.000"),
            ("returned", "1.000"),
        ):
            materials.record_movement(
                organization_id=data.organization_id,
                work_order_id=data.work_order_id,
                material_id=material.id,
                payload=WorkOrderSiteMaterialMovementCreate(
                    movement_type=movement_type,
                    quantity=Decimal(quantity),
                ),
                actor_user_id=data.actor_user_id,
            )

        pdf_bytes, filename = _build_report(db, data)

    assert pdf_bytes == b"%PDF-test-report"
    assert filename.endswith(".pdf")

    report_text = _flowable_text(captured["story"])

    assert "Borehole inspection completed." in report_text
    assert "Inspected casing and pump assembly." in report_text
    assert "Customer was present at handover." in report_text
    assert "Work completed satisfactorily." in report_text
    assert "Customer-visible update: site inspection completed." in report_text

    assert "Cement" in report_text
    assert "20 Bags" in report_text
    assert "10 Bags" in report_text
    assert "4 Bags" in report_text
    assert "1 Bags" in report_text

    assert "PRIVATE INTERNAL NOTE - DO NOT SHOW" not in report_text
    assert "PRIVATE REJECTION REASON - DO NOT SHOW" not in report_text
    assert "PRIVATE CUSTOMER PHONE" not in report_text
    assert "PRIVATE INTERNAL NOTE BODY - DO NOT SHOW" not in report_text


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (
            datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc),
            "1 Dec 2026, 9:00 AM",
        ),
        (
            datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc),
            "1 Dec 2026, 12:00 PM",
        ),
        (date(2026, 12, 1), "1 Dec 2026"),
        (None, ""),
    ],
)
def test_work_order_report_date_formatting(
    value: object,
    expected: str,
) -> None:
    """Job reports display readable dates instead of ISO timestamps."""

    assert DocumentPDFService._report_date(value) == expected


@pytest.mark.parametrize(
    ("value", "timezone_name", "expected"),
    [
        (
            datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc),
            "Africa/Lagos",
            "1 Dec 2026, 10:00 AM",
        ),
        (
            datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc),
            "UTC",
            "1 Dec 2026, 9:00 AM",
        ),
        (
            datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc),
            "Invalid/Timezone",
            "1 Dec 2026, 9:00 AM",
        ),
        (
            date(2026, 12, 1),
            "Africa/Lagos",
            "1 Dec 2026",
        ),
    ],
)
def test_work_order_report_date_uses_organization_timezone(
    value: object,
    timezone_name: str,
    expected: str,
) -> None:
    """Aware datetimes use the workspace timezone; dates stay unchanged."""

    assert (
        DocumentPDFService._report_date(value, timezone_name)
        == expected
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("4.000", "4"),
        ("4.500", "4.5"),
        ("0.250", "0.25"),
        ("12.125", "12.125"),
        ("0.000", "0"),
    ],
)
def test_work_order_report_quantity_formatting(
    value: str,
    expected: str,
) -> None:
    """Whole quantities lose trailing zeroes; meaningful fractions remain."""

    assert (
        DocumentPDFService._natural_quantity(Decimal(value))
        == expected
    )


@pytest.fixture
def report_api_client(
    integration_session_factory: sessionmaker[Session],
) -> Iterator[TestClient]:
    """Provide an API client connected to the PostgreSQL test database."""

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


def _register_report_api_user(
    client: TestClient,
    email: str,
) -> str:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "first_name": "Report",
            "last_name": "Tester",
            "email": email,
            "password": REPORT_API_PASSWORD,
        },
    )
    assert response.status_code == 200, response.text
    return str(response.json()["access_token"])


def _create_report_api_organization(
    client: TestClient,
    token: str,
    name: str,
) -> uuid.UUID:
    response = client.post(
        "/api/v1/organizations",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": name,
            "country": "Nigeria",
            "timezone": "Africa/Lagos",
        },
    )
    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["id"])


def test_work_order_report_api_returns_pdf_attachment(
    report_api_client: TestClient,
    integration_session_factory: sessionmaker[Session],
) -> None:
    """The report endpoint returns a downloadable PDF attachment."""

    token_id = uuid.uuid4().hex
    email = f"report-api-{token_id}@tests.novera.app"
    organization_ids: list[uuid.UUID] = []

    try:
        access_token = _register_report_api_user(
            report_api_client,
            email,
        )

        organization_id = _create_report_api_organization(
            report_api_client,
            access_token,
            f"Report API Test {token_id[:8]}",
        )
        organization_ids.append(organization_id)

        with integration_session_factory() as db:
            customer = Customer(
                organization_id=organization_id,
                name="Report API Customer",
            )
            db.add(customer)
            db.flush()

            work_order = WorkOrder(
                organization_id=organization_id,
                customer_id=customer.id,
                work_order_number=f"RPT-{token_id[:12]}",
                title="PDF API test work order",
                status="draft",
                priority="normal",
            )
            db.add(work_order)
            db.commit()

            work_order_id = work_order.id
            work_order_number = work_order.work_order_number

        response = report_api_client.get(
            (
                f"/api/v1/organizations/{organization_id}"
                f"/work-orders/{work_order_id}/report.pdf"
            ),
            headers={
                "Authorization": f"Bearer {access_token}",
            },
        )

        assert response.status_code == 200, response.text
        assert response.headers["content-type"] == "application/pdf"
        assert response.headers["content-disposition"] == (
            f'attachment; filename="job-report-{work_order_number}.pdf"'
        )
        assert response.content.startswith(b"%PDF")

    finally:
        with integration_session_factory() as db:
            if organization_ids:
                organizations = (
                    db.query(Organization)
                    .filter(Organization.id.in_(organization_ids))
                    .all()
                )
                for organization in organizations:
                    db.delete(organization)
                db.flush()

            user = (
                db.query(User)
                .filter(User.email == email)
                .one_or_none()
            )
            if user is not None:
                db.delete(user)

            db.commit()
