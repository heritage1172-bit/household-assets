import importlib.util
from pathlib import Path

import pytest


SCRIPT_PATH = Path(__file__).parents[1] / "scripts" / "add_indexes.py"
REQUIRED_ENV = {
    "Web_DB_HOST": "db.example.internal",
    "Web_DB_USER": "indexer",
    "Web_DB_PASS": "test-only-password",
    "Web_DB_NAME": "household_assets_test",
}


def load_script_module():
    spec = importlib.util.spec_from_file_location("add_indexes", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_get_db_config_returns_environment_values(monkeypatch):
    module = load_script_module()
    for name, value in REQUIRED_ENV.items():
        monkeypatch.setenv(name, value)

    assert module.get_db_config() == {
        "host": REQUIRED_ENV["Web_DB_HOST"],
        "user": REQUIRED_ENV["Web_DB_USER"],
        "password": REQUIRED_ENV["Web_DB_PASS"],
        "database": REQUIRED_ENV["Web_DB_NAME"],
    }


@pytest.mark.parametrize("missing_name", REQUIRED_ENV)
def test_get_db_config_rejects_missing_environment_variable(monkeypatch, missing_name):
    module = load_script_module()
    for name, value in REQUIRED_ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv(missing_name)

    with pytest.raises(RuntimeError, match=missing_name):
        module.get_db_config()
