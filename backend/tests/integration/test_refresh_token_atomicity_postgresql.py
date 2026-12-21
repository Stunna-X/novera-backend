from __future__ import annotations

import hashlib
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import HTTPException

import app.services.auth_service as auth_service_module
from app.models.refresh_token import RefreshToken
from app.models.user import User, UserStatus
from app.services.auth_service import AuthService


def _create_user_and_refresh_token(
    integration_session_factory,
) -> tuple[object, str, str]:
    raw_token = secrets.token_urlsafe(48)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    email = f"atomic-refresh-{uuid4().hex}@example.test"

    with integration_session_factory() as db:
        user = User(
            first_name="Atomic",
            last_name="Refresh",
            email=email,
            password_hash="initial-test-password-hash",
            status=UserStatus.ACTIVE,
            email_verified=True,
        )
        db.add(user)
        db.flush()

        user_id = user.id

        db.add(
            RefreshToken(
                user_id=user_id,
                token_hash=token_hash,
                expires_at=datetime.now(UTC) + timedelta(days=1),
                revoked=False,
            )
        )
        db.commit()

    return user_id, raw_token, token_hash


def _cleanup_user(integration_session_factory, user_id) -> None:
    with integration_session_factory() as db:
        db.query(RefreshToken).filter(
            RefreshToken.user_id == user_id,
        ).delete(synchronize_session=False)

        db.query(User).filter(
            User.id == user_id,
        ).delete(synchronize_session=False)

        db.commit()


def test_refresh_rolls_back_claim_and_insert_on_failure(
    integration_session_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed replacement insert must restore the original token."""
    user_id, raw_token, token_hash = _create_user_and_refresh_token(
        integration_session_factory,
    )

    monkeypatch.setattr(
        auth_service_module,
        "verify_refresh_token",
        lambda token: {
            "sub": str(user_id),
            "exp": int((datetime.now(UTC) + timedelta(days=1)).timestamp()),
        },
    )

    try:
        with integration_session_factory() as db:
            service = AuthService(db)
            original_add = service.refresh_tokens.add_token

            def add_then_fail(record):
                original_add(record)
                raise RuntimeError("simulated replacement insert failure")

            service.refresh_tokens.add_token = add_then_fail

            with pytest.raises(
                RuntimeError,
                match="simulated replacement insert failure",
            ):
                service.refresh(raw_token)

        with integration_session_factory() as db:
            tokens = (
                db.query(RefreshToken)
                .filter(RefreshToken.user_id == user_id)
                .all()
            )

            assert len(tokens) == 1
            assert tokens[0].token_hash == token_hash
            assert tokens[0].revoked is False

    finally:
        _cleanup_user(integration_session_factory, user_id)


def test_concurrent_refresh_requests_claim_token_only_once(
    integration_session_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Concurrent refreshes cannot both consume the same token."""
    user_id, raw_token, token_hash = _create_user_and_refresh_token(
        integration_session_factory,
    )

    monkeypatch.setattr(
        auth_service_module,
        "verify_refresh_token",
        lambda token: {"sub": str(user_id)},
    )

    barrier = Barrier(2, timeout=15)

    def attempt_refresh() -> str:
        with integration_session_factory() as db:
            service = AuthService(db)
            original_claim = service.refresh_tokens.claim_active_token

            def synchronized_claim(requested_hash, now):
                barrier.wait()
                return original_claim(requested_hash, now)

            service.refresh_tokens.claim_active_token = synchronized_claim

            def build_replacement(user):
                replacement_token = secrets.token_urlsafe(48)
                replacement_hash = hashlib.sha256(
                    replacement_token.encode("utf-8")
                ).hexdigest()

                record = RefreshToken(
                    user_id=user.id,
                    token_hash=replacement_hash,
                    expires_at=datetime.now(UTC) + timedelta(days=1),
                    revoked=False,
                )

                return (
                    {
                        "access_token": secrets.token_urlsafe(32),
                        "refresh_token": replacement_token,
                        "token_type": "Bearer",
                    },
                    record,
                )

            service._build_tokens_for_user = build_replacement

            try:
                service.refresh(raw_token)
                return "success"
            except HTTPException as exc:
                if exc.status_code == 401:
                    return "rejected"
                raise

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(attempt_refresh),
                executor.submit(attempt_refresh),
            ]
            outcomes = [future.result(timeout=45) for future in futures]

        assert outcomes.count("success") == 1, outcomes
        assert outcomes.count("rejected") == 1, outcomes

        with integration_session_factory() as db:
            tokens = (
                db.query(RefreshToken)
                .filter(RefreshToken.user_id == user_id)
                .all()
            )

            assert len(tokens) == 2
            assert any(token.token_hash == token_hash for token in tokens)
            assert all(token.revoked for token in tokens)

    finally:
        _cleanup_user(integration_session_factory, user_id)
