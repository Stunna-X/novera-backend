"""Work-order site-material schema validation tests."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.work_order_site_material import (
    WorkOrderSiteMaterialCreate,
    WorkOrderSiteMaterialListResponse,
    WorkOrderSiteMaterialMovementCreate,
    WorkOrderSiteMaterialMovementResponse,
    WorkOrderSiteMaterialResponse,
    WorkOrderSiteMaterialUpdate,
)


def test_create_schema_trims_material_name_and_unit() -> None:
    payload = WorkOrderSiteMaterialCreate(
        material_name="  Cement  ",
        unit=" Bags ",
        quoted_quantity="20",
    )

    assert payload.material_name == "Cement"
    assert payload.unit == "Bags"
    assert payload.quoted_quantity == Decimal("20")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("material_name", ""),
        ("material_name", "   "),
        ("unit", ""),
        ("unit", "   "),
    ],
)
def test_create_schema_rejects_blank_text(
    field: str,
    value: str,
) -> None:
    with pytest.raises(ValidationError):
        WorkOrderSiteMaterialCreate(
            **{
                "material_name": "Cement",
                "unit": "Bags",
                "quoted_quantity": "20",
                field: value,
            }
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("material_name", "C" * 201),
        ("unit", "U" * 41),
    ],
)
def test_create_schema_rejects_text_over_maximum_length(
    field: str,
    value: str,
) -> None:
    with pytest.raises(ValidationError):
        WorkOrderSiteMaterialCreate(
            **{
                "material_name": "Cement",
                "unit": "Bags",
                "quoted_quantity": "20",
                field: value,
            }
        )


@pytest.mark.parametrize(
    "quantity",
    ["0", "-1", "1.0001", "100000000000"],
)
def test_create_schema_rejects_invalid_quoted_quantity(
    quantity: str,
) -> None:
    with pytest.raises(ValidationError):
        WorkOrderSiteMaterialCreate(
            material_name="Cement",
            unit="Bags",
            quoted_quantity=quantity,
        )


@pytest.mark.parametrize(
    "quantity",
    ["1", "0.001", "20.125", "99999999999.999"],
)
def test_create_schema_accepts_valid_quoted_quantities(
    quantity: str,
) -> None:
    payload = WorkOrderSiteMaterialCreate(
        material_name="Cement",
        unit="Bags",
        quoted_quantity=quantity,
    )

    assert payload.quoted_quantity == Decimal(quantity)


def test_update_schema_preserves_empty_patch_semantics() -> None:
    payload = WorkOrderSiteMaterialUpdate()

    assert payload.model_dump(exclude_unset=True) == {}


def test_update_schema_includes_only_supplied_fields() -> None:
    payload = WorkOrderSiteMaterialUpdate(
        quoted_quantity="25",
    )

    assert payload.model_dump(exclude_unset=True) == {
        "quoted_quantity": Decimal("25"),
    }


def test_update_schema_normalizes_text() -> None:
    payload = WorkOrderSiteMaterialUpdate(
        material_name="  Diesel  ",
        unit=" Litres ",
    )

    assert payload.material_name == "Diesel"
    assert payload.unit == "Litres"


def test_update_schema_preserves_explicit_null_values() -> None:
    payload = WorkOrderSiteMaterialUpdate(
        material_name=None,
        quoted_quantity=None,
    )

    assert payload.model_dump(exclude_unset=True) == {
        "material_name": None,
        "quoted_quantity": None,
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("material_name", ""),
        ("material_name", "   "),
        ("unit", ""),
        ("unit", "   "),
    ],
)
def test_update_schema_rejects_blank_text(
    field: str,
    value: str,
) -> None:
    with pytest.raises(ValidationError):
        WorkOrderSiteMaterialUpdate(**{field: value})


@pytest.mark.parametrize(
    "quantity",
    ["0", "-1", "1.0001", "100000000000"],
)
def test_update_schema_rejects_invalid_quoted_quantity(
    quantity: str,
) -> None:
    with pytest.raises(ValidationError):
        WorkOrderSiteMaterialUpdate(quoted_quantity=quantity)


@pytest.mark.parametrize(
    "movement_type",
    ["received", "used", "damaged", "returned"],
)
def test_movement_schema_accepts_valid_movement_types(
    movement_type: str,
) -> None:
    payload = WorkOrderSiteMaterialMovementCreate(
        movement_type=movement_type,
        quantity="5",
    )

    assert payload.movement_type == movement_type
    assert payload.quantity == Decimal("5")


def test_movement_schema_rejects_invalid_movement_type() -> None:
    with pytest.raises(ValidationError):
        WorkOrderSiteMaterialMovementCreate(
            movement_type="transferred",
            quantity="5",
        )


@pytest.mark.parametrize(
    "quantity",
    ["0", "-1", "1.0001", "100000000000"],
)
def test_movement_schema_rejects_invalid_quantity(
    quantity: str,
) -> None:
    with pytest.raises(ValidationError):
        WorkOrderSiteMaterialMovementCreate(
            movement_type="received",
            quantity=quantity,
        )


def test_movement_schema_trims_note() -> None:
    payload = WorkOrderSiteMaterialMovementCreate(
        movement_type="received",
        quantity="10",
        note="  Delivery from supplier  ",
    )

    assert payload.note == "Delivery from supplier"


@pytest.mark.parametrize("note", [None, "", "   "])
def test_movement_schema_normalizes_empty_note(
    note: str | None,
) -> None:
    payload = WorkOrderSiteMaterialMovementCreate(
        movement_type="received",
        quantity="10",
        note=note,
    )

    assert payload.note is None


def test_movement_schema_rejects_note_over_maximum_length() -> None:
    with pytest.raises(ValidationError):
        WorkOrderSiteMaterialMovementCreate(
            movement_type="received",
            quantity="10",
            note="N" * 2001,
        )


def test_movement_response_schema_validates_movement_data() -> None:
    movement_id = uuid.uuid4()
    material_id = uuid.uuid4()
    user_id = uuid.uuid4()
    created_at = datetime.now(timezone.utc)

    payload = WorkOrderSiteMaterialMovementResponse(
        id=movement_id,
        material_id=material_id,
        recorded_by_user_id=user_id,
        movement_type="received",
        quantity=Decimal("20"),
        note="Delivery",
        created_at=created_at,
    )

    assert payload.id == movement_id
    assert payload.material_id == material_id
    assert payload.recorded_by_user_id == user_id
    assert payload.quantity == Decimal("20")


def test_material_response_schema_validates_balances_and_history() -> None:
    material_id = uuid.uuid4()
    work_order_id = uuid.uuid4()
    movement_id = uuid.uuid4()
    created_at = datetime.now(timezone.utc)

    movement = WorkOrderSiteMaterialMovementResponse(
        id=movement_id,
        material_id=material_id,
        recorded_by_user_id=None,
        movement_type="received",
        quantity=Decimal("20"),
        note=None,
        created_at=created_at,
    )

    payload = WorkOrderSiteMaterialResponse(
        id=material_id,
        work_order_id=work_order_id,
        material_name="Cement",
        unit="Bags",
        quoted_quantity=Decimal("25"),
        total_received=Decimal("20"),
        total_used=Decimal("5"),
        total_damaged=Decimal("0"),
        total_returned=Decimal("0"),
        remaining_quantity=Decimal("15"),
        shortage_quantity=Decimal("5"),
        is_active=True,
        created_at=created_at,
        updated_at=created_at,
        movements=[movement],
    )

    assert payload.id == material_id
    assert payload.quoted_quantity == Decimal("25")
    assert payload.remaining_quantity == Decimal("15")
    assert payload.shortage_quantity == Decimal("5")
    assert len(payload.movements) == 1


def test_material_list_response_validates_items_and_total() -> None:
    payload = WorkOrderSiteMaterialListResponse(
        items=[],
        total=0,
    )

    assert payload.items == []
    assert payload.total == 0

