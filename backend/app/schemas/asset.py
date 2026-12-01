"""
Asset schemas.

Defines request validation and API responses
for organization operational assets.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


AssetType = Literal[
    "equipment",
    "vehicle",
    "machine",
    "tool",
    "generator",
    "pump",
    "other",
]

AssetStatus = Literal[
    "available",
    "in_use",
    "maintenance",
]


class CreateAssetSchema(BaseModel):
    """Payload used to create an asset."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    asset_type: AssetType = "equipment"

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip()

            if not value:
                raise ValueError("Asset name cannot be empty.")

        return value

    @field_validator("asset_type", mode="before")
    @classmethod
    def normalize_asset_type(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class UpdateAssetSchema(BaseModel):
    """Payload used to update selected asset fields."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=160)
    asset_type: AssetType | None = None
    status: AssetStatus | None = None

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip()

            if not value:
                raise ValueError("Asset name cannot be empty.")

        return value

    @field_validator("asset_type", "status", mode="before")
    @classmethod
    def normalize_choices(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class AssetResponse(BaseModel):
    """Asset returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    asset_code: str
    name: str
    asset_type: AssetType
    status: AssetStatus
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AssetListResponse(BaseModel):
    """Paginated asset collection."""

    items: list[AssetResponse] = Field(default_factory=list)
    total: int = Field(ge=0)
    skip: int = Field(ge=0)
    limit: int = Field(ge=1)
