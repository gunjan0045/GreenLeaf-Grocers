import csv
from datetime import datetime
import io
import sqlite3


def login_cashier(client):
    return client.post("/login", data={"username": "test-cashier", "password": "cashier-pass"})


def create_product(client, name="Apples", price=2.50, stock=10, reorder_level=2):
    with sqlite3.connect(client.app.state.database_path) as connection:
        cursor = connection.execute(
            """INSERT INTO products (name, category, unit_price, stock_qty, reorder_level)
               VALUES (?, 'Fruit', ?, ?, ?)""",
            (name, price, stock, reorder_level),
        )
        return cursor.lastrowid


def post_bill(client, product_ids, quantities, discount="0", **extra_fields):
    form_data = {
        "product_id": [str(product_id) for product_id in product_ids],
        "quantity": [str(quantity) for quantity in quantities],
        "discount": discount,
    }
    form_data.update(extra_fields)
    return client.post(
        "/billing",
        data=form_data,
        follow_redirects=False,
    )


def test_cashier_pos_page_renders_search_catalogue_and_server_fields(client):
    login_cashier(client)
    product_id = create_product(client, name="POS Apples", stock=7)

    response = client.get("/billing")

    assert response.status_code == 200
    assert "Search products" in response.text
    assert "POS Apples" in response.text
    assert 'id="pos-app"' in response.text
    assert "/static/billing.js" in response.text
    assert 'name="discount"' in response.text
    assert f'"product_id": {product_id}' in response.text


def test_admin_cannot_access_cashier_billing(client):
    client.post(
        "/login",
        data={"username": "test-admin", "password": "admin-pass", "role": "admin"},
    )

    assert client.get("/billing").status_code == 403
    assert post_bill(client, [1], [1]).status_code == 403


def test_cashier_can_create_bill_with_multiple_items_and_discount(client):
    login_cashier(client)
    apples_id = create_product(client, "Apples", 2.50, 10)
    milk_id = create_product(client, "Milk", 3.25, 8)

    response = post_bill(client, [apples_id, milk_id], [2, 1], discount="1.25")

    assert response.status_code == 303
    receipt = client.get(response.headers["location"])
    assert receipt.status_code == 200
    assert "Total" in receipt.text
    assert "7.00" in receipt.text
    assert "₹7.00" in receipt.text
    assert "test-cashier · cashier" in receipt.text
    assert "Sign out" in receipt.text
    with sqlite3.connect(client.app.state.database_path) as connection:
        assert connection.execute("SELECT stock_qty FROM products WHERE product_id = ?", (apples_id,)).fetchone()[0] == 8
        assert connection.execute("SELECT stock_qty FROM products WHERE product_id = ?", (milk_id,)).fetchone()[0] == 7
        assert connection.execute("SELECT COUNT(*) FROM sale_items").fetchone()[0] == 2
        sale = connection.execute(
            "SELECT bill_no, payment_method, payment_status FROM sales"
        ).fetchone()
        assert sale[0].startswith("GL-")
        assert sale[1] == "Cash"
        assert sale[2] == "Pending"


def test_checkout_saves_customer_fields_and_selected_method(client):
    login_cashier(client)
    product_id = create_product(client)

    response = post_bill(
        client,
        [product_id],
        [1],
        customer_name="Mina Patel",
        customer_phone="555-0101",
        payment_method="UPI",
    )

    sale_id = int(response.headers["location"].rsplit("/", 1)[-1])
    receipt = client.get(response.headers["location"])

    assert response.status_code == 303
    assert "Mina Patel" in receipt.text
    assert "555-0101" in receipt.text
    assert "Pending" in receipt.text
    assert "Mark as Paid" in receipt.text
    assert 'name="payment_method"' in receipt.text
    with sqlite3.connect(client.app.state.database_path) as connection:
        sale = connection.execute(
            "SELECT bill_no, customer_name, customer_phone, payment_method, payment_status "
            "FROM sales WHERE sale_id = ?",
            (sale_id,),
        ).fetchone()
    assert sale[0] == f"GL-{datetime.now().year}-{sale_id:04d}"
    assert sale[1:] == ("Mina Patel", "555-0101", "UPI", "Pending")


def test_payment_method_validation_rejects_unknown_values(client):
    login_cashier(client)
    product_id = create_product(client)

    response = post_bill(client, [product_id], [1], payment_method="Wire Transfer")

    assert response.status_code == 400
    assert "Choose Cash, UPI, or Card" in response.text
    with sqlite3.connect(client.app.state.database_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM sales").fetchone()[0] == 0


def test_mark_as_paid_updates_owned_bill_and_rejects_invalid_method(client):
    login_cashier(client)
    product_id = create_product(client)
    response = post_bill(client, [product_id], [1])
    sale_id = int(response.headers["location"].rsplit("/", 1)[-1])

    invalid = client.post(f"/sales/{sale_id}/payment", data={"payment_method": "Cheque"})
    assert invalid.status_code == 400

    paid = client.post(
        f"/sales/{sale_id}/payment",
        data={"payment_method": "Cash"},
        follow_redirects=True,
    )
    assert paid.status_code == 200
    assert "Cash" in paid.text
    assert "Paid" in paid.text
    assert "Mark as Paid" not in paid.text
    with sqlite3.connect(client.app.state.database_path) as connection:
        status = connection.execute(
            "SELECT payment_method, payment_status FROM sales WHERE sale_id = ?",
            (sale_id,),
        ).fetchone()
    assert status == ("Cash", "Paid")


def test_recent_bills_lists_only_current_cashiers_bills(client):
    login_cashier(client)
    first_product = create_product(client, name="First Item")
    second_product = create_product(client, name="Second Item")
    first = post_bill(client, [first_product], [1])
    second = post_bill(client, [second_product], [1])
    first_id = int(first.headers["location"].rsplit("/", 1)[-1])
    second_id = int(second.headers["location"].rsplit("/", 1)[-1])

    response = client.get("/sales/recent")

    assert response.status_code == 200
    assert f"GL-{datetime.now().year}-{first_id:04d}" in response.text
    assert f"GL-{datetime.now().year}-{second_id:04d}" in response.text
    assert "Reopen" in response.text


def test_admin_cannot_access_cashier_recent_bills(client):
    client.post("/login", data={"username": "test-admin", "password": "admin-pass", "role": "admin"})

    assert client.get("/sales/recent").status_code == 403


def test_paid_cashier_receipt_hides_pending_payment_controls(client):
    login_cashier(client)
    product_id = create_product(client)
    response = post_bill(client, [product_id], [1], payment_method="UPI")
    sale_id = int(response.headers["location"].rsplit("/", 1)[-1])
    client.post(f"/sales/{sale_id}/payment", data={"payment_method": "Cash"})

    receipt = client.get(f"/sales/{sale_id}")

    assert receipt.status_code == 200
    assert "Paid" in receipt.text
    assert "Demo only" not in receipt.text
    assert "Mark as Paid" not in receipt.text


def test_cashier_cannot_mark_another_cashiers_bill_as_paid(client):
    login_cashier(client)
    product_id = create_product(client)
    response = post_bill(client, [product_id], [1])
    sale_id = int(response.headers["location"].rsplit("/", 1)[-1])
    client.post("/logout")
    with sqlite3.connect(client.app.state.database_path) as connection:
        connection.execute("UPDATE sales SET user_id = -1 WHERE sale_id = ?", (sale_id,))
        connection.commit()
    login_cashier(client)

    assert client.post(
        f"/sales/{sale_id}/payment", data={"payment_method": "Cash"}
    ).status_code == 404


def test_overselling_rejects_bill_without_deducting_any_stock(client):
    login_cashier(client)
    apples_id = create_product(client, "Apples", stock=2)
    milk_id = create_product(client, "Milk", stock=5)

    response = post_bill(client, [apples_id, milk_id], [3, 1])

    assert response.status_code == 400
    assert "Not enough stock for Apples." in response.text
    with sqlite3.connect(client.app.state.database_path) as connection:
        assert connection.execute("SELECT stock_qty FROM products WHERE product_id = ?", (apples_id,)).fetchone()[0] == 2
        assert connection.execute("SELECT stock_qty FROM products WHERE product_id = ?", (milk_id,)).fetchone()[0] == 5
        assert connection.execute("SELECT COUNT(*) FROM sales").fetchone()[0] == 0


def test_zero_and_negative_quantities_are_rejected(client):
    login_cashier(client)
    product_id = create_product(client)

    for quantity in ["0", "-1"]:
        response = post_bill(client, [product_id], [quantity])
        assert response.status_code == 400
        assert "quantity must be a whole number greater than zero" in response.text


def test_discount_cannot_exceed_subtotal(client):
    login_cashier(client)
    product_id = create_product(client, price=2.50)

    response = post_bill(client, [product_id], [1], discount="3.00")

    assert response.status_code == 400
    assert "Discount cannot be greater" in response.text
    with sqlite3.connect(client.app.state.database_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM sales").fetchone()[0] == 0


def test_empty_bill_is_rejected(client):
    login_cashier(client)

    response = post_bill(client, [""], [""])

    assert response.status_code == 400
    assert "Add at least one product" in response.text


def test_cashier_can_download_bill_csv(client):
    login_cashier(client)
    product_id = create_product(client, "Apples", price=2.50)
    response = post_bill(client, [product_id], [2])
    sale_id = response.headers["location"].split("/")[-1]

    csv_response = client.get(f"/sales/{sale_id}/csv")

    assert csv_response.status_code == 200
    assert "attachment; filename=bill-" in csv_response.headers["content-disposition"]
    assert "Unit Price (INR)" in csv_response.text
    assert "Total (INR)" in csv_response.text
    rows = list(csv.reader(io.StringIO(csv_response.text)))
    assert ["Apples", "2", "2.50", "5.00"] in rows


def test_cashier_cannot_view_another_cashiers_bill(client):
    login_cashier(client)
    product_id = create_product(client)
    response = post_bill(client, [product_id], [1])
    sale_id = response.headers["location"].split("/")[-1]
    client.post("/logout")
    with sqlite3.connect(client.app.state.database_path) as connection:
        connection.execute("UPDATE sales SET user_id = -1 WHERE sale_id = ?", (sale_id,))
        connection.commit()
    login_cashier(client)

    assert client.get(f"/sales/{sale_id}").status_code == 404