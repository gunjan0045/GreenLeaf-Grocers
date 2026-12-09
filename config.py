"""Deployment paths and local configuration for GreenLeaf."""

import json
import os


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATABASE = os.path.join(BASE_DIR, "greenleaf.db")
SCHEMA_FILE = os.path.join(BASE_DIR, "schema.sql")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")
CSV_DIR = os.path.join(BASE_DIR, "csv")
EXPORT_DIR = os.path.join(BASE_DIR, "exports")
LOCAL_SETTINGS_FILE = os.path.join(BASE_DIR, "local_settings.json")


def _local_settings() -> dict:
    try:
        with open(LOCAL_SETTINGS_FILE, encoding="utf-8") as settings_file:
            settings = json.load(settings_file)
        return settings if isinstance(settings, dict) else {}
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return {}


def get_setting(name: str, default: str = "") -> str:
    """Read a setting from the environment, then local_settings.json."""
    environment_value = os.environ.get(name)
    if environment_value is not None and environment_value != "":
        return environment_value
    local_value = _local_settings().get(name, default)
    return str(local_value) if local_value is not None else default


def get_database_path() -> str:
    configured_path = get_setting("DATABASE_PATH", DEFAULT_DATABASE)
    if not os.path.isabs(configured_path):
        configured_path = os.path.join(BASE_DIR, configured_path)
    return os.path.abspath(configured_path)
