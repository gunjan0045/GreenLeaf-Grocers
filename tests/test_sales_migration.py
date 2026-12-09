import sqlite3

from database.db import connect_db, init_db


def test_legacy_sales_rows_are_preserved_and_backfilled(tmp_path):
    database_path = tmp_path / "legacy_inventory.db"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL
            );
            CREATE TABLE sales (
                sale_id INTEGER PRIMARY KEY AUTOINCREMENT,
                sale_date TEXT NOT NULL,
                sale_time TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                discount REAL NOT NULL DEFAULT 0,
                total_amount REAL NOT NULL
            );
            INSERT INTO users (user_id, username, password_hash, role)
                VALUES (1, 'legacy-cashier', 'hashed-value', 'cashier');
            INSERT INTO sales (sale_id, sale_date, sale_time, user_id, discount, total_amount)
                VALUES (7, '2025-04-03', '10:15:00', 1, 0, 12.50);
            """
        )

    init_db(database_path)
    with connect_db(database_path) as connection:
        sale = connection.execute("SELECT * FROM sales WHERE sale_id = 7").fetchone()
        user = connection.execute(
            "SELECT full_name FROM users WHERE user_id = 1"
        ).fetchone()
        assert user["full_name"] == ""
        assert sale["sale_id"] == 7
        assert sale["total_amount"] == 12.50
        assert sale["bill_no"] == "GL-2025-0007"
        assert sale["customer_name"] is None
        assert sale["customer_phone"] is None
        assert sale["payment_method"] == "Cash"
        assert sale["payment_status"] == "Paid"

    init_db(database_path)
    with connect_db(database_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM sales").fetchone()[0] == 1
        assert connection.execute("SELECT bill_no FROM sales WHERE sale_id = 7").fetchone()[0] == "GL-2025-0007"


def test_legacy_users_gain_nullable_email_without_losing_login_identity(tmp_path):
    database_path = tmp_path / "legacy_users.db"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """CREATE TABLE users (
                   user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                   username TEXT NOT NULL UNIQUE,
                   password_hash TEXT NOT NULL,
                   role TEXT NOT NULL
               )"""
        )
        connection.execute(
            "INSERT INTO users (username, password_hash, role) VALUES ('old-admin', 'hash', 'admin')"
        )

    init_db(database_path)
    with connect_db(database_path) as connection:
        legacy = connection.execute(
            "SELECT username, email, full_name FROM users WHERE username = 'old-admin'"
        ).fetchone()
        assert tuple(legacy) == ("old-admin", None, "")
        connection.execute(
            "INSERT INTO users (username, email, full_name, password_hash, role) "
            "VALUES ('new@example.com', 'new@example.com', 'New User', 'hash', 'cashier')"
        )
        try:
            connection.execute(
                "INSERT INTO users (username, email, full_name, password_hash, role) "
                "VALUES ('NEW@example.com', 'NEW@example.com', 'Duplicate', 'hash', 'cashier')"
            )
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError("Email uniqueness should ignore letter case.")