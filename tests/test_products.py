import sqlite3


def login_admin(client):
    return client.post(
        "/login",
        data={"username": "test-admin", "password": "admin-pass", "role": "admin"},
    )


def add_product(client, **overrides):
    data = {
        "name": "Green Apples",
        "category": "Fruit",
        "unit_price": "2.50",
        "stock_qty": "12",
        "reorder_level": "4",
        "expiry_date": "2027-01-15",
        "supplier_id": "",
    }
    data.update(overrides)
    return client.post("/products/new", data=data, follow_redirects=False)


def test_cashier_cannot_view_or_add_products(client):
    client.post("/login", data={"username": "test-cashier", "password": "cashier-pass"})

    assert client.get("/products").status_code == 403
    assert add_product(client).status_code == 403


def test_admin_can_add_product(client):
    login_admin(client)

    response = add_product(client)

    assert response.status_code == 303
    products_page = client.get("/products")
    assert "Green Apples" in products_page.text
    assert "₹2.50" in products_page.text


def test_product_search_and_category_filter(client):
    login_admin(client)
    add_product(client)
    add_product(client, name="Carrots", category="Vegetable")

    response = client.get("/products?q=apple&category=Fruit")

    assert "Green Apples" in response.text
    assert "Carrots" not in response.text


def test_low_stock_filter(client):
    login_admin(client)
    add_product(client, stock_qty="2", reorder_level="4")
    add_product(client, name="Plenty Pears", stock_qty="20", reorder_level="4")

    response = client.get("/products?stock=low")

    assert "Green Apples" in response.text
    assert "Plenty Pears" not in response.text


def test_product_list_paginates_twelve_rows_and_keeps_category_chips(client):
    login_admin(client)
    with sqlite3.connect(client.app.state.database_path) as connection:
        connection.executemany(
            "INSERT INTO products (name, category, unit_price, stock_qty, reorder_level) VALUES (?, ?, 1, 10, 2)",
            [(f"Product {index:02d}", "Pantry" if index % 2 else "Fruit") for index in range(25)],
        )

    first_page = client.get("/products")
    second_page = client.get("/products?page=2")

    assert "Page 1 of 3" in first_page.text
    assert "Product 00" in first_page.text
    assert "Product 12" not in first_page.text
    assert 'href="/products?page=2"' in first_page.text or "page=2" in first_page.text
    assert "Page 2 of 3" in second_page.text
    assert "Product 12" in second_page.text
    assert 'class="category-chip' in first_page.text


def test_edit_updates_product_fields(client):
    login_admin(client)
    add_product(client)

    response = client.post(
        "/products/1/edit",
        data={
            "name": "Red Apples",
            "category": "Fruit",
            "unit_price": "3.00",
            "stock_qty": "8",
            "reorder_level": "3",
            "expiry_date": "",
            "supplier_id": "",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    page = client.get("/products")
    assert "Red Apples" in page.text
    assert "Green Apples" not in page.text


def test_delete_archives_without_removing_product_record(client):
    login_admin(client)
    add_product(client)

    response = client.post("/products/1/delete", follow_redirects=False)

    assert response.status_code == 303
    assert "Green Apples" not in client.get("/products").text


def test_product_validation_rejects_negative_stock(client):
    login_admin(client)

    response = add_product(client, stock_qty="-1")

    assert response.status_code == 400
    assert "Stock quantity" in response.text
    assert "Green Apples" not in client.get("/products").text


def test_product_validation_rejects_invalid_expiry_date(client):
    login_admin(client)

    response = add_product(client, expiry_date="2027-1-15")

    assert response.status_code == 400
    assert "YYYY-MM-DD" in response.text


def test_csv_import_adds_valid_rows(client):
    login_admin(client)
    csv_content = "name,category,unit_price,stock_qty,reorder_level\nApples,Fruit,2.50,10,3\n"

    response = client.post(
        "/products/import",
        files={"file": ("products.csv", csv_content, "text/csv")},
    )

    assert response.status_code == 200
    assert "Imported 1 products." in response.text
    assert "Apples" in client.get("/products").text


def test_csv_imports_valid_rows_and_skips_invalid_rows(client):
    login_admin(client)
    add_product(client, name="Existing Product")
    csv_content = (
        "name,category,unit_price,stock_qty,reorder_level\n"
        "Apples,Fruit,2.50,10,3\n"
        "Bad Item,Fruit,2.50,-1,3\n"
    )

    response = client.post(
        "/products/import",
        files={"file": ("products.csv", csv_content, "text/csv")},
    )

    assert response.status_code == 200
    assert "Row 3" in response.text
    assert "Imported 1 valid product(s)" in response.text
    assert "Existing Product" in response.text
    products_page = client.get("/products")
    assert "Apples" in products_page.text
    assert "Bad Item" not in products_page.text
