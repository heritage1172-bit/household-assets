"""Shared pytest fixtures for the Household Assets test suite."""

import os
from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

# Ensure JWT_SECRET_KEY is set before importing backend modules
os.environ.setdefault("JWT_SECRET_KEY", "test-jwt-secret-key-for-pytest-only-do-not-use-in-production-2026")

from main import app
from auth.jwt import create_access_token
from middleware.security import limiter


@pytest.fixture
def client():
    """Yield a FastAPI TestClient."""
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin_token():
    """Return a valid JWT token for the admin user 'damo'."""
    return create_access_token(subject="damo", expires_delta=timedelta(hours=1))


@pytest.fixture
def restricted_token():
    """Return a valid JWT token for the restricted user 'huxf'."""
    return create_access_token(subject="huxf", expires_delta=timedelta(hours=1))


@pytest.fixture
def auth_headers_admin(admin_token):
    """Return Authorization headers for admin requests."""
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture
def auth_headers_restricted(restricted_token):
    """Return Authorization headers for restricted user requests."""
    return {"Authorization": f"Bearer {restricted_token}"}


@pytest.fixture
def mock_db():
    """Mock get_db_connection for all route modules.

    Yields a MagicMock cursor. Usage in tests:
        mock_db.fetchall.return_value = [{"账户": "test"}]
    """
    modules_to_patch = [
        "routes.auth.get_db_connection",
        "routes.investments.get_db_connection",
        "routes.admin.get_db_connection",
        "main.get_db_connection",
    ]
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_conn.cursor.return_value = mock_cursor
    mock_conn.is_connected.return_value = True

    patches = [patch(m, return_value=mock_conn) for m in modules_to_patch]
    for p in patches:
        p.start()
    try:
        yield mock_cursor
    finally:
        for p in patches:
            p.stop()


@pytest.fixture(autouse=True)
def disable_rate_limiting():
    """Disable SlowAPI rate limiting for all tests to avoid 429 errors."""
    original_limiter = app.state.limiter
    from slowapi import Limiter
    from slowapi.util import get_remote_address
    app.state.limiter = Limiter(key_func=get_remote_address, enabled=False)
    yield
    app.state.limiter = original_limiter


@pytest.fixture(autouse=True)
def reset_user_permissions():
    """Reset USER_PERMISSIONS to known state before each test."""
    from auth.jwt import USER_PERMISSIONS
    original = dict(USER_PERMISSIONS)
    # Ensure test users exist
    USER_PERMISSIONS["damo"] = {
        "type": "all",
        "description": "管理员，查看所有数据"
    }
    USER_PERMISSIONS["huxf"] = {
        "type": "restricted",
        "allowed_combinations": [
            {"account": "富途证券", "holder": "胡向方", "coefficient": 1.0},
            {"account": "华宝证券", "holder": "张虹", "coefficient": 0.25}
        ],
        "description": "受限用户，只能查看指定组合"
    }
    yield
    USER_PERMISSIONS.clear()
    USER_PERMISSIONS.update(original)
