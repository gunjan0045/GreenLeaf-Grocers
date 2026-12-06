def test_login_redirects_to_role_dashboard(client):
    response = client.post(
        "/login",
        data={"username": "test-admin", "password": "admin-pass"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert "Admin Dashboard" in response.text


def test_invalid_password_shows_friendly_error(client):
    response = client.post(
        "/login",
        data={"username": "test-admin", "password": "wrong-pass"},
    )

    assert response.status_code == 400
    assert "Username or password is incorrect." in response.text


def test_login_requires_authentication(client):
    response = client.get("/admin")

    assert response.status_code == 401


def test_home_redirects_unauthenticated_user_to_login(client):
    response = client.get("/", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_cashier_cannot_open_admin_dashboard(client):
    client.post("/login", data={"username": "test-cashier", "password": "cashier-pass"})

    response = client.get("/admin")

    assert response.status_code == 403


def test_admin_cannot_open_cashier_dashboard(client):
    client.post("/login", data={"username": "test-admin", "password": "admin-pass"})

    response = client.get("/cashier")

    assert response.status_code == 403


def test_role_change_in_database_takes_effect_for_existing_session(client, tmp_path):
    client.post("/login", data={"username": "test-admin", "password": "admin-pass"})
    database_path = tmp_path / "test_inventory.db"
    import sqlite3

    with sqlite3.connect(database_path) as connection:
        connection.execute("UPDATE users SET role = 'cashier' WHERE username = 'test-admin'")

    response = client.get("/admin")

    assert response.status_code == 403