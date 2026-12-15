import sqlite3


def test_login_redirects_to_role_dashboard(client):
    response = client.post(
        "/login",
        data={"username": "test-admin", "password": "admin-pass", "role": "admin"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert "Admin Dashboard" in response.text


def test_invalid_password_shows_friendly_error(client):
    response = client.post(
        "/login",
        data={"username": "test-admin", "password": "wrong-pass", "role": "admin"},
    )

    assert response.status_code == 400
    assert "Email, password, or account type is incorrect." in response.text


def test_login_requires_authentication(client):
    response = client.get("/admin")

    assert response.status_code == 401


def test_home_shows_role_specific_login_and_signup_options(client):
    response = client.get("/")

    assert response.status_code == 200
    assert 'href="/login?role=admin"' in response.text
    assert 'href="/login?role=cashier"' in response.text
    assert 'href="/signup?role=admin"' in response.text
    assert 'href="/signup?role=cashier"' in response.text


def test_home_explains_about_and_three_workflow_steps(client):
    response = client.get("/")

    assert response.status_code == 200
    assert "About GreenLeaf" in response.text
    assert "How it works" in response.text
    assert "Keep stock current" in response.text
    assert "Make checkout clear" in response.text
    assert "Know what needs care" in response.text


def test_login_rejects_credentials_for_the_wrong_selected_role(client):
    response = client.post(
        "/login",
        data={"username": "test-admin", "password": "admin-pass", "role": "cashier"},
    )

    assert response.status_code == 400
    assert "account type is incorrect" in response.text


def test_cashier_can_sign_up_and_log_in(client):
    response = client.post(
        "/signup",
        data={
            "full_name": "Avery Morgan",
            "email": "Avery.Morgan@example.com",
            "password": "secure-pass-1",
            "confirm_password": "secure-pass-1",
            "role": "cashier",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/login?role=cashier&created=1"
    dashboard = client.post(
        "/login",
        data={"email": "avery.morgan@EXAMPLE.com", "password": "secure-pass-1", "role": "cashier"},
        follow_redirects=True,
    )
    assert "Cashier Dashboard" in dashboard.text
    assert "Good to see you, <strong>Avery Morgan</strong>." in dashboard.text
    assert "new-cashier</strong>" not in dashboard.text


def test_signup_requires_full_name(client):
    response = client.post(
        "/signup",
        data={
            "full_name": "   ",
            "email": "named@example.com",
            "password": "secure-pass-1",
            "confirm_password": "secure-pass-1",
            "role": "cashier",
        },
    )

    assert response.status_code == 400
    assert "Please enter your full name." in response.text


def test_signup_has_accessible_password_visibility_toggle(client):
    response = client.get("/signup?role=cashier")

    assert response.status_code == 200
    assert 'data-password-toggle' in response.text
    assert 'aria-pressed="false"' in response.text
    assert "Show passwords" in response.text
    assert 'id="confirm_password"' in response.text
    assert 'name="email"' in response.text
    assert 'name="username"' not in response.text


def test_admin_signup_requires_configured_registration_code(client, monkeypatch):
    monkeypatch.setenv("ADMIN_SIGNUP_CODE", "owner-code")

    response = client.post(
        "/signup",
        data={
            "full_name": "New Admin",
            "email": "new-admin@example.com",
            "password": "secure-pass-1",
            "confirm_password": "secure-pass-1",
            "role": "admin",
            "admin_code": "",
        },
    )

    assert response.status_code == 400
    assert "Admin registration code is missing or incorrect" in response.text


def test_admin_signup_works_with_registration_code(client, monkeypatch):
    monkeypatch.setenv("ADMIN_SIGNUP_CODE", "owner-code-2026")

    response = client.post(
        "/signup",
        data={
            "full_name": "New Admin",
            "email": "new-admin@example.com",
            "password": "secure-pass-1",
            "confirm_password": "secure-pass-1",
            "role": "admin",
            "admin_code": "owner-code-2026",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    with sqlite3.connect(client.app.state.database_path) as connection:
        role = connection.execute(
            "SELECT role FROM users WHERE email = 'new-admin@example.com'"
        ).fetchone()[0]
    assert role == "admin"


def test_signup_rejects_short_password_and_duplicate_username(client):
    response = client.post(
        "/signup",
        data={
            "full_name": "Short Pass User",
            "email": "short-pass@example.com",
            "password": "short",
            "confirm_password": "short",
            "role": "cashier",
        },
    )
    assert response.status_code == 400
    assert "at least 8 characters" in response.text

    with sqlite3.connect(client.app.state.database_path) as connection:
        connection.execute(
            "UPDATE users SET email = 'test-admin@example.com' WHERE username = 'test-admin'"
        )
    response = client.post(
        "/signup",
        data={
            "full_name": "Duplicate User",
            "email": "TEST-ADMIN@example.com",
            "password": "secure-pass-1",
            "confirm_password": "secure-pass-1",
            "role": "cashier",
        },
    )
    assert response.status_code == 400
    assert "email address is already registered" in response.text


def test_new_account_signs_in_by_email_not_an_arbitrary_username(client):
    client.post(
        "/signup",
        data={
            "full_name": "Email User",
            "email": "email.user@example.com",
            "password": "secure-pass-1",
            "confirm_password": "secure-pass-1",
            "role": "cashier",
        },
    )

    invalid = client.post(
        "/login",
        data={"username": "email-user", "password": "secure-pass-1", "role": "cashier"},
    )
    valid = client.post(
        "/login",
        data={"email": "EMAIL.USER@example.com", "password": "secure-pass-1", "role": "cashier"},
        follow_redirects=True,
    )

    assert invalid.status_code == 400
    assert "Cashier Dashboard" in valid.text


def test_cashier_cannot_open_admin_dashboard(client):
    client.post("/login", data={"username": "test-cashier", "password": "cashier-pass"})

    response = client.get("/admin")

    assert response.status_code == 403


def test_admin_cannot_open_cashier_dashboard(client):
    client.post("/login", data={"username": "test-admin", "password": "admin-pass", "role": "admin"})

    response = client.get("/cashier")

    assert response.status_code == 403


def test_role_change_in_database_takes_effect_for_existing_session(client, tmp_path):
    client.post("/login", data={"username": "test-admin", "password": "admin-pass", "role": "admin"})
    database_path = tmp_path / "test_inventory.db"
    with sqlite3.connect(database_path) as connection:
        connection.execute("UPDATE users SET role = 'cashier' WHERE username = 'test-admin'")

    response = client.get("/admin")

    assert response.status_code == 403

def test_evaluator_signup_and_login(client, monkeypatch):
    monkeypatch.setattr("routes.auth.get_setting", lambda key: "")
    assert 'name="admin_code"' not in client.get("/signup?role=admin").text
    email = "evaluator@example.com"
    password = "secure-pass-1"
    signup = client.post("/signup", data={
        "full_name": "Evaluator", "email": email, "role": "admin",
        "password": password, "confirm_password": password,
    }, follow_redirects=False)
    assert signup.status_code == 303
    login = client.post("/login", data={
        "username": email, "password": password, "role": "admin",
    }, follow_redirects=True)
    assert "Admin Dashboard" in login.text
