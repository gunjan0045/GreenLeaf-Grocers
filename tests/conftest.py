import sqlite3

import pytest
from fastapi.testclient import TestClient
from werkzeug.security import generate_password_hash

from app import create_app


@pytest.fixture
def client(tmp_path):
    database_path = tmp_path / "test_inventory.db"
    application = create_app(database_path)
    connection = sqlite3.connect(database_path)
    connection.executemany(
        "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
        [
            ("test-admin", generate_password_hash("admin-pass"), "admin"),
            ("test-cashier", generate_password_hash("cashier-pass"), "cashier"),
        ],
    )
    connection.commit()
    connection.close()

    with TestClient(application) as test_client:
        yield test_client