from datetime import date, timedelta
import sqlite3
from datetime import datetime


def login_admin(client):
    return client.post(
        "/login",
        data={"username": "test-admin", "password": "admin-pass", "role": "admin"},
    )


def add_sale(client, sale_date, total, product_id, quantity, price):
    with sqlite3.connect(client.app.state.database_path) as connection:
        cursor = connection.execute(
            "INSERT INTO sales (sale_date, sale_time, user_id, discount, total_amount) VALUES (?, '12:00:00', 1, 0, ?)",
            (sale_date, total),
        )
        connection.execute(
            "INSERT INTO sale_items (sale_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
            (cursor.lastrowid, product_id, quantity, price),
        )


def test_reports_calculate_date_range_metrics_and_category_share(client):
    today = date.today()
    with sqlite3.connect(client.app.state.database_path) as connection:
        connection.execute(
            "INSERT INTO products (name, category, unit_price, stock_qty, reorder_level) VALUES ('Apples', 'Fruit', 2, 8, 2)"
        )
        connection.execute(
            "INSERT INTO products (name, category, unit_price, stock_qty, reorder_level) VALUES ('Milk', 'Dairy', 3, 12, 4)"
        )
    add_sale(client, today.isoformat(), 4, 1, 2, 2)
    add_sale(client, (today - timedelta(days=1)).isoformat(), 3, 2, 3, 1)
    login_admin(client)

    response = client.get(f"/reports?start_date={today - timedelta(days=2)}&end_date={today}&metric=quantity")

    assert response.status_code == 200
    assert "Daily quantities" in response.text
    assert "Top category share" in response.text
    assert "57.1%" in response.text
    assert "₹7.00" in response.text
    assert "0.25×" in response.text


def test_reports_respect_selected_dates(client):
    today = date.today()
    with sqlite3.connect(client.app.state.database_path) as connection:
        connection.execute(
            "INSERT INTO products (name, category, unit_price, stock_qty, reorder_level) VALUES ('Apples', 'Fruit', 2, 8, 2)"
        )
    add_sale(client, today.isoformat(), 5, 1, 1, 5)
    add_sale(client, (today - timedelta(days=10)).isoformat(), 20, 1, 4, 5)
    login_admin(client)

    response = client.get(f"/reports?start_date={today.isoformat()}&end_date={today.isoformat()}")

    assert response.status_code == 200
    assert "5.00" in response.text
    assert "20.00" not in response.text


def test_report_chart_has_date_controls_and_can_reset_its_view(client):
    login_admin(client)
    start = date.today() - timedelta(days=29)
    end = date.today()

    response = client.get(
        f"/reports?start_date={start.isoformat()}&end_date={end.isoformat()}"
    )

    assert response.status_code == 200
    assert "rangeselector" in response.text
    assert "rangeslider" in response.text
    assert '"displayModeBar": true' in response.text
    assert '"doubleClick": "reset"' in response.text


def test_reports_show_low_stock_near_expiry_and_slow_moving_alerts(client):
    today = date.today()
    with sqlite3.connect(client.app.state.database_path) as connection:
        connection.execute(
            "INSERT INTO products (name, category, unit_price, stock_qty, reorder_level, expiry_date) VALUES ('Short Stock', 'Fruit', 1, 1, 3, ?)",
            ((today + timedelta(days=5)).isoformat(),),
        )
        connection.execute(
            "INSERT INTO products (name, category, unit_price, stock_qty, reorder_level) VALUES ('Slow Seller', 'Pantry', 2, 30, 2)"
        )
    login_admin(client)

    response = client.get("/reports")

    assert response.status_code == 200
    assert "Short Stock" in response.text
    assert "Near expiry" in response.text
    assert "Slow Seller" in response.text


def test_cashier_cannot_open_reports_or_export_csv(client):
    client.post("/login", data={"username": "test-cashier", "password": "cashier-pass", "role": "cashier"})

    assert client.get("/reports").status_code == 403
    assert client.get("/reports/export.csv").status_code == 403


def test_invalid_report_dates_show_friendly_error(client):
    login_admin(client)

    response = client.get("/reports?start_date=2026-2-3&end_date=2026-02-04")

    assert response.status_code == 400
    assert "Dates must use YYYY-MM-DD" in response.text


def test_csv_export_contains_daily_report_rows(client):
    today = date.today()
    with sqlite3.connect(client.app.state.database_path) as connection:
        connection.execute(
            "INSERT INTO products (name, category, unit_price, stock_qty, reorder_level) VALUES ('Apples', 'Fruit', 2, 8, 2)"
        )
    add_sale(client, today.isoformat(), 5, 1, 1, 5)
    login_admin(client)

    response = client.get(
        f"/reports/export.csv?report_type=daily&start_date={today.isoformat()}&end_date={today.isoformat()}"
    )

    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert "bill_count" in response.text
    assert "revenue_inr" in response.text
    assert today.isoformat() in response.text


def test_admin_dashboard_shows_kpis_and_alert_counts(client):
    login_admin(client)

    response = client.get("/admin")

    assert response.status_code == 200
    assert "Revenue today" in response.text
    assert "Bills today" in response.text
    assert "Daily revenue" in response.text
    assert "Needs a look" in response.text


def test_admin_dashboard_revenue_and_bill_count_are_for_today(client):
    today = date.today()
    with sqlite3.connect(client.app.state.database_path) as connection:
        connection.execute(
            "INSERT INTO products (name, category, unit_price, stock_qty, reorder_level) VALUES ('Apples', 'Fruits', 5, 20, 2)"
        )
    add_sale(client, today.isoformat(), 12.5, 1, 2, 6.25)
    add_sale(client, (today - timedelta(days=1)).isoformat(), 40, 1, 8, 5)
    login_admin(client)

    response = client.get("/admin")

    assert response.status_code == 200
    assert "12.50" in response.text
    assert "Bills today" in response.text


def test_cashier_dashboard_shows_today_totals_and_latest_five_bills(client):
    from tests.test_billing import create_product, login_cashier, post_bill

    login_cashier(client)
    product_id = create_product(client, stock=20)
    sale_ids = []
    for _ in range(6):
        response = post_bill(client, [product_id], [1])
        sale_ids.append(int(response.headers["location"].rsplit("/", 1)[-1]))

    dashboard = client.get("/cashier")

    assert dashboard.status_code == 200
    assert "Your bills today" in dashboard.text
    assert "Your sales today" in dashboard.text
    latest_bill_no = f"GL-{datetime.now().year}-{sale_ids[-1]:04d}"
    oldest_bill_no = f"GL-{datetime.now().year}-{sale_ids[0]:04d}"
    assert latest_bill_no in dashboard.text
    assert oldest_bill_no not in dashboard.text
    assert "Recent bills" in dashboard.text