"""Tests for Pydantic schema validation rules.

RED phase: These tests should FAIL before validators are added to schemas.py.
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from pydantic import ValidationError
from models.schemas import (
    LoginModel,
    DateParam,
    PermissionEntry,
    AdminUserCreate,
)


def test_login_password_too_short():
    """Password shorter than 8 chars must raise ValidationError."""
    try:
        LoginModel(username="a", password="short")
        assert False, "Expected ValidationError for short password"
    except ValidationError:
        pass


def test_login_password_valid():
    """Password of at least 8 chars must succeed."""
    model = LoginModel(username="a", password="longenough")
    assert model.password == "longenough"


def test_date_invalid_month():
    """Date with invalid month must raise ValidationError."""
    try:
        DateParam(date="2024-13-01")
        assert False, "Expected ValidationError for invalid date"
    except ValidationError:
        pass


def test_coefficient_out_of_range():
    """Coefficient > 1.0 must raise ValidationError."""
    try:
        PermissionEntry(account="a", holder="b", coefficient=1.5)
        assert False, "Expected ValidationError for coefficient > 1"
    except ValidationError:
        pass


def test_invalid_role():
    """Role other than 'admin' or 'user' must raise ValidationError."""
    try:
        AdminUserCreate(username="a", password="longenough", role="superuser")
        assert False, "Expected ValidationError for invalid role"
    except ValidationError:
        pass


if __name__ == "__main__":
    test_login_password_too_short()
    print("PASS: test_login_password_too_short")

    test_login_password_valid()
    print("PASS: test_login_password_valid")

    test_date_invalid_month()
    print("PASS: test_date_invalid_month")

    test_coefficient_out_of_range()
    print("PASS: test_coefficient_out_of_range")

    test_invalid_role()
    print("PASS: test_invalid_role")

    print("\nAll RED tests passed (they should fail before validators are added)")
