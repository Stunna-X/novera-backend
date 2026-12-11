"""Shared PostgreSQL integration-test fixtures."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from dotenv import dotenv_values
from sqlalchemy import create_engine, delete, inspect, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401
from app.models.customer import Customer
from app.models.organization import Organization
from app.models.user import User
from app.models.work_order import WorkOrder


# ---------------------------------------------------------------------------
# Test environment configuration
# ---------------------------------------------------------------------------
#
# Do NOT call load_dotenv() here.
#
# The application's .env contains development settings such as:
#
#     APP_ENV=development
#     DEBUG=true
#
# Loading the entire file into os.environ contaminates the pytest process
# and causes unrelated production-configuration tests to see DEBUG=true.
#
# Instead, read the .env file without loading it globally and expose ONLY
# TEST_DATABASE_URL to the integration-test process.
# ---------------------------------------------------------------------------

_ENV_FILE = Path(".env")

if not os.getenv("TEST_DATABASE_URL") and _ENV_FILE.is_file():
    _test_env = dotenv_values(_ENV_FILE)
    _test_database_url = _test_env.get("TEST_DATABASE_URL")

    if _test_database_url:
        os.environ["TEST_DATABASE_URL"] = _test_database_url


@dataclass(frozen=True)
class TenantIntegrationData:
    """Identifiers for one isolated tenant integration-test dataset."""

    organization_id: uuid.UUID
    other_organization_id: uuid.UUID
    actor_user_id: uuid.UUID
    work_order_id: uuid.UUID
    second_work_order_id: uuid.UUID


def _required_test_database_url() -> str:
    """Return and validate the dedicated PostgreSQL test URL."""

    database_url = os.getenv("TEST_DATABASE_URL")

    if not database_url:
        pytest.skip(
            "TEST_DATABASE_URL is required for PostgreSQL "
            "integration tests."
        )

    url = make_url(database_url)
    database_name = (url.database or "").lower()

    if not url.get_backend_name().startswith("postgresql"):
        pytest.fail(
            "TEST_DATABASE_URL must use PostgreSQL.",
            pytrace=False,
        )

    if "test" not in database_name:
        pytest.fail(
            "Refusing to run integration tests against a database "
            "whose name does not contain 'test'.",
            pytrace=False,
        )

    return database_url


@pytest.fixture(scope="session")
def integration_engine() -> Iterator[Engine]:
    """Provide the migrated dedicated PostgreSQL test engine."""

    engine = create_engine(
        _required_test_database_url(),
        pool_pre_ping=True,
    )

    with engine.connect() as connection:
        if not inspect(connection).has_table("alembic_version"):
            pytest.fail(
                "The test database is not migrated. Run Alembic "
                "upgrade head against TEST_DATABASE_URL first.",
                pytrace=False,
            )

        connection.execute(text("SELECT 1"))

    yield engine

    engine.dispose()


@pytest.fixture(scope="session")
def integration_session_factory(
    integration_engine: Engine,
) -> sessionmaker[Session]:
    """Create independent sessions for concurrency testing."""

    return sessionmaker(
        bind=integration_engine,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )


@pytest.fixture
def tenant_integration_data(
    integration_session_factory: sessionmaker[Session],
) -> Iterator[TenantIntegrationData]:
    """Create and later remove one isolated tenant test dataset."""

    token = uuid.uuid4().hex

    organization = Organization(
        id=uuid.uuid4(),
        name=f"Tenant Integration {token}",
        slug=f"tenant-integration-{token}",
        timezone="UTC",
    )
    other_organization = Organization(
        id=uuid.uuid4(),
        name=f"Tenant Isolation {token}",
        slug=f"tenant-isolation-{token}",
        timezone="UTC",
    )
    actor = User(
        id=uuid.uuid4(),
        first_name="Tenant",
        last_name="Tester",
        email=f"tenant-{token}@example.test",
        password_hash="integration-test-password-hash",
        email_verified=True,
    )

    customer = Customer(
        id=uuid.uuid4(),
        organization_id=organization.id,
        name=f"Integration Customer {token}",
    )

    work_order = WorkOrder(
        id=uuid.uuid4(),
        organization_id=organization.id,
        customer_id=customer.id,
        work_order_number=f"INT-{token[:10]}-1",
        title="Tenant integration work order",
        status="draft",
        priority="normal",
    )
    second_work_order = WorkOrder(
        id=uuid.uuid4(),
        organization_id=organization.id,
        customer_id=customer.id,
        work_order_number=f"INT-{token[:10]}-2",
        title="Second tenant integration work order",
        status="draft",
        priority="normal",
    )

    with integration_session_factory() as db:
        db.add_all([organization, other_organization, actor])
        db.flush()

        db.add(customer)
        db.flush()

        db.add_all([work_order, second_work_order])
        db.commit()

    data = TenantIntegrationData(
        organization_id=organization.id,
        other_organization_id=other_organization.id,
        actor_user_id=actor.id,
        work_order_id=work_order.id,
        second_work_order_id=second_work_order.id,
    )

    try:
        yield data

    finally:
        with integration_session_factory() as db:
            db.execute(
                delete(Organization).where(
                    Organization.id.in_(
                        [
                            data.organization_id,
                            data.other_organization_id,
                        ]
                    )
                )
            )
            db.execute(
                delete(User).where(User.id == data.actor_user_id)
            )
            db.commit()
