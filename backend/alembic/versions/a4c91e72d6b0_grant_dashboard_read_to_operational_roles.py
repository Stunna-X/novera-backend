"""Grant dashboard.read to existing canonical operational roles.

This migration is intentionally additive. It does not overwrite existing
permissions, create roles, or modify custom-role assignments.
"""

import uuid
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "a4c91e72d6b0"
down_revision = "f0ba33c280ea"
branch_labels = None
depends_on = None


PERMISSION_NAME = "dashboard.read"
PERMISSION_DESCRIPTION = "View the operations dashboard."

CANONICAL_ROLE_NAMES = (
    "Owner",
    "Admin",
    "Operations Manager",
    "Supervisor",
    "Viewer",
)


permissions = sa.table(
    "permissions",
    sa.column("id", postgresql.UUID(as_uuid=True)),
    sa.column("name", sa.String(100)),
    sa.column("description", sa.String(255)),
    sa.column("created_at", sa.DateTime(timezone=True)),
    sa.column("updated_at", sa.DateTime(timezone=True)),
)

roles = sa.table(
    "roles",
    sa.column("id", postgresql.UUID(as_uuid=True)),
    sa.column("name", sa.String(100)),
    sa.column("is_system", sa.Boolean()),
)

role_permissions = sa.table(
    "role_permissions",
    sa.column("id", postgresql.UUID(as_uuid=True)),
    sa.column("role_id", postgresql.UUID(as_uuid=True)),
    sa.column("permission_id", postgresql.UUID(as_uuid=True)),
    sa.column("created_at", sa.DateTime(timezone=True)),
    sa.column("updated_at", sa.DateTime(timezone=True)),
)


def upgrade() -> None:
    connection = op.get_bind()

    permission_id = connection.execute(
        sa.select(permissions.c.id).where(
            permissions.c.name == PERMISSION_NAME
        )
    ).scalar_one_or_none()

    if permission_id is None:
        permission_id = uuid.uuid4()
        now = datetime.now(UTC)

        connection.execute(
            permissions.insert().values(
                id=permission_id,
                name=PERMISSION_NAME,
                description=PERMISSION_DESCRIPTION,
                created_at=now,
                updated_at=now,
            )
        )

    for role_name in CANONICAL_ROLE_NAMES:
        role_id = connection.execute(
            sa.select(roles.c.id).where(
                roles.c.name == role_name,
                roles.c.is_system.is_(True),
            )
        ).scalar_one_or_none()

        if role_id is None:
            continue

        existing_assignment = connection.execute(
            sa.select(role_permissions.c.id).where(
                role_permissions.c.role_id == role_id,
                role_permissions.c.permission_id == permission_id,
            )
        ).scalar_one_or_none()

        if existing_assignment is not None:
            continue

        now = datetime.now(UTC)

        connection.execute(
            role_permissions.insert().values(
                id=uuid.uuid4(),
                role_id=role_id,
                permission_id=permission_id,
                created_at=now,
                updated_at=now,
            )
        )


def downgrade() -> None:
    raise RuntimeError(
        "This migration is intentionally irreversible. "
        "Existing role permissions must not be removed automatically."
    )
