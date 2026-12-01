"""Asset schema validation tests."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.asset import CreateAssetSchema, UpdateAssetSchema


LEGACY_ASSET_FIELDS = [
    "category",
    "manufacturer",
    "model_number",
    "serial_number",
    "registration_number",
    "year_of_manufacture",
    "purchase_date",
    "purchase_cost",
    "condition",
    "location",
    "last_service_date",
    "next_service_date",
    "notes",
]


def test_create_asset_schema_normalizes_name_and_type() -> None:
    payload = CreateAssetSchema(
        name="  Drilling Rig  ",
        asset_type="  MACHINE  ",
    )

    assert payload.name == "Drilling Rig"
    assert payload.asset_type == "machine"


def test_create_asset_schema_uses_default_type() -> None:
    payload = CreateAssetSchema(name="Generator")

    assert payload.asset_type == "equipment"


@pytest.mark.parametrize("legacy_field", LEGACY_ASSET_FIELDS)
def test_create_asset_schema_rejects_legacy_fields(
    legacy_field: str,
) -> None:
    with pytest.raises(ValidationError):
        CreateAssetSchema(
            name="Drilling Rig",
            **{legacy_field: "legacy value"},
        )


def test_update_asset_schema_normalizes_values() -> None:
    payload = UpdateAssetSchema(
        name="  Pump  ",
        asset_type="  PUMP  ",
        status="  AVAILABLE  ",
    )

    assert payload.name == "Pump"
    assert payload.asset_type == "pump"
    assert payload.status == "available"


def test_update_asset_schema_preserves_patch_semantics() -> None:
    payload = UpdateAssetSchema()

    assert payload.model_dump(exclude_unset=True) == {}


@pytest.mark.parametrize("legacy_field", LEGACY_ASSET_FIELDS)
def test_update_asset_schema_rejects_legacy_fields(
    legacy_field: str,
) -> None:
    with pytest.raises(ValidationError):
        UpdateAssetSchema(
            **{legacy_field: "legacy value"},
        )
