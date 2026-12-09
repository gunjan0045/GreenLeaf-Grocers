from datetime import date, timedelta
import sqlite3

import pytest
from werkzeug.security import generate_password_hash

from database.db import init_db
from seed_data import PRODUCTS_BY_CATEGORY, PRODUCT_NAMES, seed_database


def test_seed_data_creates_products_sales_and_alert_examples(tmp_path):
    database_path = tmp_path / "seed_test.db"
    init_db(database_path)
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'admin')",
            ("seed-admin", generate_password_hash("admin-pass")),
        )

    result = seed_database(database_path, announce=False)

    assert result == {"products": len(PRODUCT_NAMES), "sales": 650}
    with sqlite3.connect(database_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 80
        assert connection.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0] == 5
        assert connection.execute("SELECT COUNT(*) FROM sales").fetchone()[0] == 650
        assert connection.execute(
            "SELECT COUNT(*) FROM sales WHERE bill_no LIKE 'GL-%'"
        ).fetchone()[0] == 650
        assert connection.execute("SELECT COUNT(*) FROM sale_items").fetchone()[0] > 600
        categories = {
            row[0] for row in connection.execute("SELECT DISTINCT category FROM products")
        }
        assert categories == set(PRODUCTS_BY_CATEGORY)
        today = date.today().isoformat()
        six_months_ago = (date.today() - timedelta(days=180)).isoformat()
        assert connection.execute(
            "SELECT COUNT(*) FROM sales WHERE sale_date >= ? AND sale_date <= ?",
            (six_months_ago, today),
        ).fetchone()[0] == 650
        bill_sizes = connection.execute(
            "SELECT MIN(item_count), MAX(item_count) FROM "
            "(SELECT sale_id, COUNT(*) AS item_count FROM sale_items GROUP BY sale_id)"
        ).fetchone()
        assert bill_sizes == (2, 5)
        assert connection.execute(
            "SELECT COUNT(*) FROM products WHERE stock_qty <= reorder_level"
        ).fetchone()[0] >= 8
        expiry_limit = (date.today() + timedelta(days=15)).isoformat()
        assert connection.execute(
            "SELECT COUNT(*) FROM products WHERE expiry_date BETWEEN ? AND ?",
            (date.today().isoformat(), expiry_limit),
        ).fetchone()[0] >= 5
        slow_moving_start = (date.today() - timedelta(days=30)).isoformat()
        slow_moving = connection.execute(
            """SELECT COUNT(*) FROM products AS product
               WHERE (SELECT COALESCE(SUM(item.quantity), 0) FROM sale_items AS item
                      JOIN sales ON sales.sale_id = item.sale_id
                      WHERE item.product_id = product.product_id
                        AND sales.sale_date >= ?) < 5""",
            (slow_moving_start,),
        ).fetchone()[0]
        assert slow_moving >= 8

def test_seed_data_is_idempotent_when_run_twice(tmp_path):
    database_path = tmp_path / "seed_test.db"
    init_db(database_path)
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'admin')",
            ("seed-admin", generate_password_hash("admin-pass")),
        )
    first_result = seed_database(database_path, announce=False)
    with sqlite3.connect(database_path) as connection:
        first_counts = tuple(
            connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("products", "suppliers", "sales", "sale_items", "users")
        )

    second_result = seed_database(database_path, announce=False)

    with sqlite3.connect(database_path) as connection:
        second_counts = tuple(
            connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("products", "suppliers", "sales", "sale_items", "users")
        )
    assert second_result == first_result
    assert second_counts == first_counts


def test_seed_data_appends_to_existing_store_data_without_changing_it(tmp_path):
    database_path = tmp_path / "seed_test.db"
    init_db(database_path)
    with sqlite3.connect(database_path) as connection:
        user_id = connection.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'admin')",
            ("seed-admin", generate_password_hash("admin-pass")),
        ).lastrowid
        existing_product_id = connection.execute(
            "INSERT INTO products (name, category, unit_price, stock_qty, reorder_level) "
            "VALUES ('Fuji Apples', 'Fruits', 9.0, 40, 4)"
        ).lastrowid
        connection.execute(
            "INSERT INTO sales (sale_date, sale_time, user_id, discount, total_amount) "
            "VALUES ('2026-01-02', '10:00:00', ?, 0, 9.0)",
            (user_id,),
        )

    result = seed_database(database_path, announce=False)

    with sqlite3.connect(database_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM users WHERE user_id = ?", (user_id,)).fetchone()[0] == 1
        assert connection.execute("SELECT stock_qty FROM products WHERE product_id = ?", (existing_product_id,)).fetchone()[0] == 40
        assert connection.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 80
        assert connection.execute("SELECT COUNT(*) FROM sales").fetchone()[0] == 651
        assert result == {"products": 80, "sales": 650}