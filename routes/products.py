import csv
import io
import sqlite3
from datetime import date, timedelta
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import RedirectResponse

from database.db import connect_db
from utils.auth import require_role
from utils.flash import add_flash
from utils.products import validate_product_data


router = APIRouter()
ADMIN = Depends(require_role("admin"))
REQUIRED_CSV_COLUMNS = {"name", "category", "unit_price", "stock_qty", "reorder_level"}
PRODUCTS_PER_PAGE = 12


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
    page: int = 1,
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

        where_sql = " WHERE " + " AND ".join(clauses)
        total_count = connection.execute(
            "SELECT COUNT(*) FROM products" + where_sql,
            parameters,
        ).fetchone()[0]
        total_pages = max(1, (total_count + PRODUCTS_PER_PAGE - 1) // PRODUCTS_PER_PAGE)
        page = min(max(page, 1), total_pages)
        products = connection.execute(
            "SELECT * FROM products" + where_sql + " ORDER BY name LIMIT ? OFFSET ?",
            parameters + [PRODUCTS_PER_PAGE, (page - 1) * PRODUCTS_PER_PAGE],
        ).fetchall()
        categories = connection.execute(
            "SELECT DISTINCT category FROM products WHERE is_active = 1 ORDER BY category"
        ).fetchall()
    finally:
        connection.close()

    today = date.today()
    expiry_limit = (today + timedelta(days=15)).isoformat()
    products = [
        {
            **dict(product),
            "stock_status": (
                "out" if product["stock_qty"] == 0
                else "low" if product["stock_qty"] <= product["reorder_level"]
                else "in"
            ),
            "expiry_soon": bool(
                product["expiry_date"]
                and today.isoformat() <= product["expiry_date"] <= expiry_limit
            ),
        }
        for product in products
    ]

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
            "message_type": "success",
            "page": page,
            "total_pages": total_pages,
            "total_count": total_count,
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
    add_flash(request, "Product added.")
    return RedirectResponse("/products", status_code=303)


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
    add_flash(request, "Product updated.")
    return RedirectResponse("/products", status_code=303)


@router.post("/products/{product_id}/delete", name="product_delete")
def product_delete(request: Request, product_id: int, user: dict = ADMIN):
    connection = connect_db(request.app.state.database_path)
    try:
        connection.execute("UPDATE products SET is_active = 0 WHERE product_id = ?", (product_id,))
        connection.commit()
    finally:
        connection.close()
    add_flash(request, "Product archived.")
    return RedirectResponse("/products", status_code=303)


@router.post("/products/import", name="products_import")
async def products_import(
    request: Request,
    file: UploadFile = File(...),
    user: dict = ADMIN,
):
    contents = await file.read(2_000_001)
    errors = []
    rows_to_insert = []
    imported_count = 0
    message = ""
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
                        if None in row:
                            product, row_errors = None, ["This row has more values than the CSV header."]
                        else:
                            product, row_errors = validate_product_data(row)
                        if product and not _supplier_exists(connection, product["supplier_id"]):
                            row_errors.append("The selected supplier does not exist.")
                        if row_errors:
                            errors.extend(f"Row {row_number}: {error}" for error in row_errors)
                        else:
                            rows_to_insert.append((row_number, product))
                    if not rows_to_insert and not errors:
                        errors.append("CSV contains no product rows.")
                    for row_number, product in rows_to_insert:
                        try:
                            connection.execute("SAVEPOINT import_product")
                            connection.execute(
                                """INSERT INTO products
                                   (name, category, unit_price, stock_qty, reorder_level, expiry_date, supplier_id)
                                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                                tuple(product[key] for key in (
                                    "name", "category", "unit_price", "stock_qty", "reorder_level", "expiry_date", "supplier_id"
                                )),
                            )
                            connection.execute("RELEASE SAVEPOINT import_product")
                            imported_count += 1
                        except sqlite3.IntegrityError:
                            connection.execute("ROLLBACK TO SAVEPOINT import_product")
                            connection.execute("RELEASE SAVEPOINT import_product")
                            errors.append(
                                f"Row {row_number}: This product could not be saved. Check the values and try again."
                            )
                    connection.commit()
                finally:
                    connection.close()
        except (UnicodeDecodeError, csv.Error):
            errors.append("Could not read this file as a UTF-8 CSV.")

    if not errors:
        return RedirectResponse(
            "/products?" + urlencode({"message": f"Imported {imported_count} products."}),
            status_code=303,
        )

    if imported_count:
        skipped_count = len({error.partition(":")[0] for error in errors if error.startswith("Row ")})
        message = (
            f"Imported {imported_count} valid product(s). Skipped {skipped_count} row(s) with errors; "
            "review the details below."
        )
    else:
        message = "No products were imported. Please fix the CSV errors listed below and try again."

    connection = connect_db(request.app.state.database_path)
    try:
        total_count = connection.execute(
            "SELECT COUNT(*) FROM products WHERE is_active = 1"
        ).fetchone()[0]
        total_pages = max(1, (total_count + PRODUCTS_PER_PAGE - 1) // PRODUCTS_PER_PAGE)
        products = connection.execute(
            "SELECT * FROM products WHERE is_active = 1 ORDER BY name LIMIT ?",
            (PRODUCTS_PER_PAGE,),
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
            "message": message,
            "message_type": "success" if imported_count else "danger",
            "import_errors": errors,
            "page": 1,
            "total_pages": total_pages,
            "total_count": total_count,
        },
        status_code=200 if imported_count else 400,
    )
