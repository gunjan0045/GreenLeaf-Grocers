import csv
import io
import sqlite3
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import RedirectResponse

from database.db import connect_db
from utils.auth import require_role
from utils.products import validate_product_data


router = APIRouter()
ADMIN = Depends(require_role("admin"))
REQUIRED_CSV_COLUMNS = {"name", "category", "unit_price", "stock_qty", "reorder_level"}


def _suppliers(database_path: str):
    connection = connect_db(database_path)
    try:
        return connection.execute(
            "SELECT supplier_id, name FROM suppliers ORDER BY name"
        ).fetchall()
    finally:
        connection.close()


def _render_product_form(request: Request, data: dict, errors: list[str], product_id=None):
    return request.app.state.templates.TemplateResponse(
        request=request,
        name="product_form.html",
        context={
            "user": request.state.user,
            "data": data,
            "errors": errors,
            "suppliers": _suppliers(request.app.state.database_path),
            "product_id": product_id,
        },
        status_code=400 if errors else 200,
    )


def _supplier_exists(connection: sqlite3.Connection, supplier_id):
    if supplier_id is None:
        return True
    return connection.execute(
        "SELECT 1 FROM suppliers WHERE supplier_id = ?", (supplier_id,)
    ).fetchone() is not None


@router.get("/products", name="products_list")
def products_list(
    request: Request,
    q: str = "",
    category: str = "",
    stock: str = "all",
    message: str = "",
    user: dict = ADMIN,
):
    connection = connect_db(request.app.state.database_path)
    try:
        clauses = ["is_active = 1"]
        parameters = []
        if q.strip():
            clauses.append("(name LIKE ? OR category LIKE ?)")
            search_term = f"%{q.strip()}%"
            parameters.extend([search_term, search_term])
        if category.strip():
            clauses.append("category = ?")
            parameters.append(category.strip())
        if stock == "low":
            clauses.append("stock_qty <= reorder_level")

        products = connection.execute(
            "SELECT * FROM products WHERE " + " AND ".join(clauses) + " ORDER BY name",
            parameters,
        ).fetchall()
        categories = connection.execute(
            "SELECT DISTINCT category FROM products WHERE is_active = 1 ORDER BY category"
        ).fetchall()
    finally:
        connection.close()

    return request.app.state.templates.TemplateResponse(
        request=request,
        name="products.html",
        context={
            "user": user,
            "products": products,
            "categories": categories,
            "q": q,
            "category": category,
            "stock": stock,
            "message": message,
        },
    )


@router.get("/products/new", name="product_new")
def product_new(request: Request, user: dict = ADMIN):
    request.state.user = user
    return _render_product_form(request, {}, [])


@router.post("/products/new", name="product_create")
async def product_create(request: Request, user: dict = ADMIN):
    request.state.user = user
    form_data = dict(await request.form())
    product, errors = validate_product_data(form_data)
    connection = connect_db(request.app.state.database_path)
    try:
        if product and not _supplier_exists(connection, product["supplier_id"]):
            errors.append("The selected supplier does not exist.")
        if errors:
            return _render_product_form(request, form_data, errors)
        connection.execute(
            """INSERT INTO products
               (name, category, unit_price, stock_qty, reorder_level, expiry_date, supplier_id)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            tuple(product[key] for key in (
                "name", "category", "unit_price", "stock_qty", "reorder_level", "expiry_date", "supplier_id"
            )),
        )
        connection.commit()
    finally:
        connection.close()
    return RedirectResponse("/products?" + urlencode({"message": "Product added."}), status_code=303)


@router.get("/products/{product_id}/edit", name="product_edit")
def product_edit(request: Request, product_id: int, user: dict = ADMIN):
    request.state.user = user
    connection = connect_db(request.app.state.database_path)
    try:
        product = connection.execute(
            "SELECT * FROM products WHERE product_id = ? AND is_active = 1", (product_id,)
        ).fetchone()
    finally:
        connection.close()
    if product is None:
        return RedirectResponse("/products?" + urlencode({"message": "Product was not found."}), status_code=303)
    return _render_product_form(request, dict(product), [], product_id)


@router.post("/products/{product_id}/edit", name="product_update")
async def product_update(request: Request, product_id: int, user: dict = ADMIN):
    request.state.user = user
    form_data = dict(await request.form())
    product, errors = validate_product_data(form_data)
    connection = connect_db(request.app.state.database_path)
    try:
        existing = connection.execute(
            "SELECT 1 FROM products WHERE product_id = ? AND is_active = 1", (product_id,)
        ).fetchone()
        if existing is None:
            return RedirectResponse("/products?" + urlencode({"message": "Product was not found."}), status_code=303)
        if product and not _supplier_exists(connection, product["supplier_id"]):
            errors.append("The selected supplier does not exist.")
        if errors:
            return _render_product_form(request, form_data, errors, product_id)
        connection.execute(
            """UPDATE products SET name = ?, category = ?, unit_price = ?, stock_qty = ?,
               reorder_level = ?, expiry_date = ?, supplier_id = ?
               WHERE product_id = ? AND is_active = 1""",
            tuple(product[key] for key in (
                "name", "category", "unit_price", "stock_qty", "reorder_level", "expiry_date", "supplier_id"
            )) + (product_id,),
        )
        connection.commit()
    finally:
        connection.close()
    return RedirectResponse("/products?" + urlencode({"message": "Product updated."}), status_code=303)


@router.post("/products/{product_id}/delete", name="product_delete")
def product_delete(request: Request, product_id: int, user: dict = ADMIN):
    connection = connect_db(request.app.state.database_path)
    try:
        connection.execute("UPDATE products SET is_active = 0 WHERE product_id = ?", (product_id,))
        connection.commit()
    finally:
        connection.close()
    return RedirectResponse("/products?" + urlencode({"message": "Product archived."}), status_code=303)


@router.post("/products/import", name="products_import")
async def products_import(
    request: Request,
    file: UploadFile = File(...),
    user: dict = ADMIN,
):
    contents = await file.read(2_000_001)
    errors = []
    rows_to_insert = []
    if len(contents) > 2_000_000:
        errors.append("CSV file must be 2 MB or smaller.")
    else:
        try:
            text = contents.decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(text))
            columns = set(reader.fieldnames or [])
            missing_columns = REQUIRED_CSV_COLUMNS - columns
            if missing_columns:
                errors.append("CSV is missing required columns: " + ", ".join(sorted(missing_columns)) + ".")
            else:
                connection = connect_db(request.app.state.database_path)
                try:
                    for row_number, row in enumerate(reader, start=2):
                        product, row_errors = validate_product_data(row)
                        if product and not _supplier_exists(connection, product["supplier_id"]):
                            row_errors.append("The selected supplier does not exist.")
                        if row_errors:
                            errors.extend(f"Row {row_number}: {error}" for error in row_errors)
                        else:
                            rows_to_insert.append(product)
                    if not rows_to_insert and not errors:
                        errors.append("CSV contains no product rows.")
                    if errors:
                        connection.rollback()
                    else:
                        connection.executemany(
                            """INSERT INTO products
                               (name, category, unit_price, stock_qty, reorder_level, expiry_date, supplier_id)
                               VALUES (?, ?, ?, ?, ?, ?, ?)""",
                            [tuple(product[key] for key in (
                                "name", "category", "unit_price", "stock_qty", "reorder_level", "expiry_date", "supplier_id"
                            )) for product in rows_to_insert],
                        )
                        connection.commit()
                finally:
                    connection.close()
        except (UnicodeDecodeError, csv.Error):
            errors.append("Could not read this file as a UTF-8 CSV.")

    if not errors:
        return RedirectResponse(
            "/products?" + urlencode({"message": f"Imported {len(rows_to_insert)} products."}),
            status_code=303,
        )

    connection = connect_db(request.app.state.database_path)
    try:
        products = connection.execute(
            "SELECT * FROM products WHERE is_active = 1 ORDER BY name"
        ).fetchall()
        categories = connection.execute(
            "SELECT DISTINCT category FROM products WHERE is_active = 1 ORDER BY category"
        ).fetchall()
    finally:
        connection.close()

    return request.app.state.templates.TemplateResponse(
        request=request,
        name="products.html",
        context={
            "user": user,
            "products": products,
            "categories": categories,
            "q": "",
            "category": "",
            "stock": "all",
            "message": "",
            "import_errors": errors,
        },
        status_code=400 if errors else 200,
    )