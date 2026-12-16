"""Shared pytest fixtures for the Household Assets test suite."""

import os
from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("JWT_SECRET_KEY", "test-jwt-secret-key-for-pytest-only-do-not-use-in-production-2026")

from main import app
from auth.jwt import create_access_token


@pytest.fixture
def client():
    """Yield a FastAPI TestClient."""
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin_token():
    """Return a valid JWT token for the admin user 'test_admin'."""
    return create_access_token(subject="test_admin", expires_delta=timedelta(hours=1))


@pytest.fixture
def member_token():
    """Return a valid JWT token for a non-admin user."""
    return create_access_token(subject="member_user", expires_delta=timedelta(hours=1))


@pytest.fixture
def auth_headers_admin(admin_token):
    """Return Authorization headers for admin requests."""
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture
def auth_headers_member(member_token):
    """Return Authorization headers for non-admin requests."""
    return {"Authorization": f"Bearer {member_token}"}


@pytest.fixture
def mock_db():
    """Mock get_db_connection for all route modules.

    Yields a MagicMock cursor. Usage in tests:
        mock_db.fetchall.return_value = [{"账户": "test"}]
    """
    modules_to_patch = [
        "auth.jwt.get_db_connection",
        "routes.auth.get_db_connection",
        "routes.admin.get_db_connection",
        "routes.trades.get_db_connection",
        "routes.ask.get_db_connection",
        "routes.holdings.get_db_connection",
        "routes.reports.get_db_connection",
        "routes.tax_reports.get_db_connection",
        "routes.admin_accounts.get_db_connection",
        "routes.filter_options.get_db_connection",
        "routes.detail_query.get_db_connection",
        "main.get_db_connection",
    ]
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_conn.cursor.return_value = mock_cursor
    mock_conn.is_connected.return_value = True

    # 默认 fetchone 返回值（含 token_version），各测试可按需覆盖
    mock_cursor.fetchone.return_value = {"角色": "member", "token_version": 0}

    # Allow tests to set fetchall return via either return_value or _test_fetchall
    mock_cursor._test_fetchall = []
    def mock_fetchall():
        # If return_value was explicitly set by a test, use it
        if mock_cursor.fetchall.return_value is not None:
            return mock_cursor.fetchall.return_value
        return mock_cursor._test_fetchall
    mock_cursor.fetchall.side_effect = mock_fetchall

    patches = [patch(module_name, return_value=mock_conn) for module_name in modules_to_patch]
    for current_patch in patches:
        current_patch.start()
    try:
        yield mock_cursor
    finally:
        for current_patch in patches:
            current_patch.stop()


@pytest.fixture(autouse=True)
def clear_role_cache():
    """Clear get_user_role_from_db TTL cache before each test for predictable mocking."""
    from auth.jwt import _role_cache
    _role_cache.clear()
    yield
    _role_cache.clear()


@pytest.fixture(autouse=True)
def disable_rate_limiting():
    """Disable SlowAPI rate limiting for all tests to avoid 429 errors."""
    original_limiter = app.state.limiter
    from slowapi import Limiter
    from slowapi.util import get_remote_address

    app.state.limiter = Limiter(key_func=get_remote_address, enabled=False)
    yield
    app.state.limiter = original_limiter
