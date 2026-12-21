"""Regression tests for removal of work-order customer references."""

from app.models.work_order import WorkOrder
from app.schemas.quote import QuoteConvertRequest
from app.schemas.work_order import (
    CreateWorkOrderSchema,
    UpdateWorkOrderSchema,
    WorkOrderResponse,
)


def test_work_order_model_has_no_customer_reference_column() -> None:
    assert "customer_reference" not in WorkOrder.__table__.columns


def test_work_order_api_schemas_have_no_customer_reference_field() -> None:
    assert "customer_reference" not in CreateWorkOrderSchema.model_fields
    assert "customer_reference" not in UpdateWorkOrderSchema.model_fields
    assert "customer_reference" not in WorkOrderResponse.model_fields


def test_quote_conversion_does_not_accept_work_order_customer_reference() -> None:
    assert "customer_reference" not in QuoteConvertRequest.model_fields
