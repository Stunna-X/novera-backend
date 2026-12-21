"""
Unit tests for work-order activity schemas.
"""

from datetime import datetime, timezone
import uuid

from app.schemas.work_order_activity import WorkOrderActivityResponse


def test_workforce_responsibility_updated_is_valid_activity_type() -> None:
    """The timeline schema must accept responsibility-update activities."""

    response = WorkOrderActivityResponse(
        id=uuid.uuid4(),
        organization_id=uuid.uuid4(),
        work_order_id=uuid.uuid4(),
        actor_user_id=None,
        actor_first_name=None,
        actor_last_name=None,
        actor_email=None,
        activity_type="workforce_responsibility_updated",
        summary="Workforce member responsibility updated.",
        from_status=None,
        to_status=None,
        note=None,
        details={},
        created_at=datetime.now(timezone.utc),
    )

    assert response.activity_type == "workforce_responsibility_updated"