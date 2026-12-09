import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import io
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, StreamingResponse

from database.db import connect_db
from utils.auth import require_role


router = APIRouter()
MONEY = Decimal("0.01")


def _money(value: Decimal) -> Decimal:
    return value.quantize(MONEY, rounding=ROUND_HALF_UP)


def _active_products(database_path: str):
    connection = connect_db(database_path)
    try:
        return connection.execute(
            "SELECT product_id, name, category, unit_price, stock_qty FROM products "
            "WHERE is_active = 1 ORDER BY name"
        ).fetchall()
    finally:
        connection.close()


PAYMENT_METHODS = {"Cash", "UPI", "Card"}


def _billing_page(
    request: Request,
    user: dict,
    errors=None,
    values=None,
    status_code=200,
    discount_value="0",
    customer_name="",
    customer_phone="",
    payment_method="Cash",
):
    form_rows = list(values or [])[:5]
    form_rows.extend([("", "")] * (5 - len(form_rows)))
    products = [dict(product) for product in _active_products(request.app.state.database_path)]
    return request.app.state.templates.TemplateResponse(
        request=request,
        name="billing.html",
        context={
            "user": user,
            "products": products,
            "errors": errors or [],
            "form_rows": form_rows,
            "discount_value": discount_value,
            "customer_name": customer_name,
            "customer_phone": customer_phone,
            "payment_method": payment_method,
        },
        status_code=status_code,
    )


@router.get("/billing", name="billing_page")
def billing_page(
    request: Request,
    user: dict = Depends(require_role("cashier")),
):
    return _billing_page(request, user)


@router.post("/billing", name="create_bill")
async def create_bill(
    request: Request,
    user: dict = Depends(require_role("cashier")),
):
    form = await request.form()
    product_ids = form.getlist("product_id")
    quantities = form.getlist("quantity")
    values = list(zip(product_ids, quantities))
    errors = []
    discount_value = form.get("discount") or "0"
    customer_name = (form.get("customer_name") or "").strip()
    customer_phone = (form.get("customer_phone") or "").strip()
    payment_method = (form.get("payment_method") or "Cash").strip()

    if payment_method not in PAYMENT_METHODS:
        errors.append("Choose Cash, UPI, or Card as the payment method.")
    if len(customer_name) > 100:
        errors.append("Customer name must be 100 characters or fewer.")
    if len(customer_phone) > 30:
        errors.append("Customer phone must be 30 characters or fewer.")

    if len(product_ids) != len(quantities):
        errors.append("Each selected product must have a quantity.")

    requested_quantities = {}
    for row_number, (raw_product_id, raw_quantity) in enumerate(values, start=1):
        raw_product_id = raw_product_id.strip()
        raw_quantity = raw_quantity.strip()
        if not raw_product_id and not raw_quantity:
            continue
        try:
            product_id = int(raw_product_id)
            if product_id < 1:
                raise ValueError
        except ValueError:
            errors.append(f"Item {row_number}: choose a valid product.")
            continue
        try:
            quantity = int(raw_quantity)
            if quantity < 1 or str(quantity) != raw_quantity:
                raise ValueError
        except ValueError:
            errors.append(f"Item {row_number}: quantity must be a whole number greater than zero.")
            continue
        requested_quantities[product_id] = requested_quantities.get(product_id, 0) + quantity

    if not requested_quantities:
        errors.append("Add at least one product to the bill.")

    try:
        discount = _money(Decimal((form.get("discount") or "0").strip()))
        if not discount.is_finite() or discount < 0:
            raise InvalidOperation
    except (InvalidOperation, ValueError):
        discount = Decimal("0.00")
        errors.append("Discount must be a non-negative amount.")

    if errors:
        return _billing_page(
            request, user, errors, values, status_code=400,
            discount_value=discount_value,
            customer_name=customer_name,
            customer_phone=customer_phone,
            payment_method=payment_method if payment_method in PAYMENT_METHODS else "Cash",
        )

    connection = connect_db(request.app.state.database_path)
    sale_id = None
    try:
        connection.execute("BEGIN IMMEDIATE")
        placeholders = ",".join("?" for _ in requested_quantities)
        products = connection.execute(
            f"SELECT product_id, name, unit_price, stock_qty FROM products "
            f"WHERE is_active = 1 AND product_id IN ({placeholders})",
            list(requested_quantities),
        ).fetchall()
        products_by_id = {product["product_id"]: product for product in products}

        for product_id, quantity in requested_quantities.items():
            product = products_by_id.get(product_id)
            if product is None:
                errors.append("A selected product is no longer available.")
            elif quantity > product["stock_qty"]:
                errors.append(f"Not enough stock for {product['name']}.")

        subtotal = _money(sum(
            (Decimal(str(products_by_id[product_id]["unit_price"])) * quantity
             for product_id, quantity in requested_quantities.items()
             if product_id in products_by_id),
            Decimal("0.00"),
        ))
        if discount > subtotal:
            errors.append("Discount cannot be greater than the bill subtotal.")

        if errors:
            connection.rollback()
        else:
            now = datetime.now()
            total_amount = _money(subtotal - discount)
            cursor = connection.execute(
                """INSERT INTO sales
                   (sale_date, sale_time, user_id, discount, total_amount,
                    bill_no, customer_name, customer_phone, payment_method, payment_status)
                   VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?, 'Pending')""",
                (
                    now.date().isoformat(), now.strftime("%H:%M:%S"), user["user_id"],
                    float(discount), float(total_amount), customer_name or None,
                    customer_phone or None, payment_method,
                ),
            )
            sale_id = cursor.lastrowid
            bill_no = f"GL-{now.year}-{sale_id:04d}"
            connection.execute(
                "UPDATE sales SET bill_no = ? WHERE sale_id = ?",
                (bill_no, sale_id),
            )
            for product_id, quantity in requested_quantities.items():
                product = products_by_id[product_id]
                stock_update = connection.execute(
                    "UPDATE products SET stock_qty = stock_qty - ? "
                    "WHERE product_id = ? AND is_active = 1 AND stock_qty >= ?",
                    (quantity, product_id, quantity),
                )
                if stock_update.rowcount != 1:
                    raise ValueError("Stock changed while this bill was being created.")
                connection.execute(
                    "INSERT INTO sale_items (sale_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
                    (sale_id, product_id, quantity, float(_money(Decimal(str(product["unit_price"])))),),
                )
            connection.commit()
    except (sqlite3.Error, ValueError):
        connection.rollback()
        errors.append("The bill could not be completed. Please check stock and try again.")
        sale_id = None
    finally:
        connection.close()

    if errors:
        return _billing_page(
            request, user, errors, values, status_code=400,
            discount_value=discount_value,
            customer_name=customer_name,
            customer_phone=customer_phone,
            payment_method=payment_method,
        )
    return RedirectResponse(url=f"/sales/{sale_id}", status_code=303)


def _sale_details(database_path: str, sale_id: int, user_id: int):
    connection = connect_db(database_path)
    try:
        sale = connection.execute(
                """SELECT sales.*,
                             COALESCE(NULLIF(users.full_name, ''), users.email, users.username) AS username
                    FROM sales
               JOIN users ON users.user_id = sales.user_id
               WHERE sales.sale_id = ? AND sales.user_id = ?""",
            (sale_id, user_id),
        ).fetchone()
        if sale is None:
            return None, []
        items = connection.execute(
            """SELECT sale_items.quantity, sale_items.price, products.name
               FROM sale_items JOIN products ON products.product_id = sale_items.product_id
               WHERE sale_items.sale_id = ? ORDER BY sale_items.sale_item_id""",
            (sale_id,),
        ).fetchall()
        return sale, items
    finally:
        connection.close()


@router.get("/sales/recent", name="recent_sales")
def recent_sales(
    request: Request,
    user: dict = Depends(require_role("cashier")),
):
    connection = connect_db(request.app.state.database_path)
    try:
        bills = connection.execute(
            """SELECT sale_id, bill_no, sale_date, sale_time, total_amount,
                      payment_method, payment_status
               FROM sales WHERE user_id = ?
               ORDER BY sale_date DESC, sale_time DESC, sale_id DESC LIMIT 50""",
            (user["user_id"],),
        ).fetchall()
    finally:
        connection.close()
    return request.app.state.templates.TemplateResponse(
        request=request,
        name="recent_bills.html",
        context={"user": user, "bills": bills},
    )


@router.post("/sales/{sale_id}/payment", name="mark_bill_paid")
async def mark_bill_paid(
    request: Request,
    sale_id: int,
    user: dict = Depends(require_role("cashier")),
):
    form = await request.form()
    payment_method = (form.get("payment_method") or "").strip()
    if payment_method not in PAYMENT_METHODS:
        raise HTTPException(status_code=400, detail="Choose Cash, UPI, or Card as the payment method.")

    connection = connect_db(request.app.state.database_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        sale = connection.execute(
            "SELECT payment_status FROM sales WHERE sale_id = ? AND user_id = ?",
            (sale_id, user["user_id"]),
        ).fetchone()
        if sale is None:
            connection.rollback()
            raise HTTPException(status_code=404, detail="Bill not found.")
        if sale["payment_status"] == "Pending":
            connection.execute(
                """UPDATE sales SET payment_method = ?, payment_status = 'Paid'
                   WHERE sale_id = ? AND user_id = ? AND payment_status = 'Pending'""",
                (payment_method, sale_id, user["user_id"]),
            )
        connection.commit()
    finally:
        connection.close()
    return RedirectResponse(url=f"/sales/{sale_id}", status_code=303)


@router.get("/sales/{sale_id}", name="sale_receipt")
def sale_receipt(
    request: Request,
    sale_id: int,
    user: dict = Depends(require_role("cashier")),
):
    sale, items = _sale_details(request.app.state.database_path, sale_id, user["user_id"])
    if sale is None:
        raise HTTPException(status_code=404, detail="Bill not found.")
    subtotal = _money(sum(
        (Decimal(str(item["price"])) * item["quantity"] for item in items),
        Decimal("0.00"),
    ))
    return request.app.state.templates.TemplateResponse(
        request=request,
        name="receipt.html",
        context={
            "user": user,
            "sale": sale,
            "items": items,
            "subtotal": subtotal,
            "demo_qr": None,
        },
    )


def _csv_safe(value):
    text = str(value)
    if text.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


@router.get("/sales/{sale_id}/csv", name="sale_csv")
def sale_csv(
    request: Request,
    sale_id: int,
    user: dict = Depends(require_role("cashier")),
):
    sale, items = _sale_details(request.app.state.database_path, sale_id, user["user_id"])
    if sale is None:
        raise HTTPException(status_code=404, detail="Bill not found.")

    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["GreenLeaf Grocers - Bill"])
    writer.writerow(["Bill No", sale["bill_no"]])
    writer.writerow(["Sale ID", sale["sale_id"]])
    writer.writerow(["Date", sale["sale_date"]])
    writer.writerow(["Time", sale["sale_time"]])
    writer.writerow(["Cashier", _csv_safe(sale["username"])])
    writer.writerow(["Customer", _csv_safe(sale["customer_name"] or "")])
    writer.writerow(["Customer Phone", _csv_safe(sale["customer_phone"] or "")])
    writer.writerow(["Payment Method", sale["payment_method"]])
    writer.writerow(["Payment Status", sale["payment_status"]])
    writer.writerow([])
    writer.writerow(["Product", "Quantity", "Unit Price (INR)", "Line Total (INR)"])
    for item in items:
        line_total = _money(Decimal(str(item["price"])) * item["quantity"])
        writer.writerow([
            _csv_safe(item["name"]), item["quantity"], f"{item['price']:.2f}", f"{line_total:.2f}"
        ])
    subtotal = _money(sum(
        (Decimal(str(item["price"])) * item["quantity"] for item in items),
        Decimal("0.00"),
    ))
    writer.writerow(["Subtotal (INR)", "", "", f"{subtotal:.2f}"])
    writer.writerow(["Discount (INR)", "", "", f"{sale['discount']:.2f}"])
    writer.writerow(["Total (INR)", "", "", f"{sale['total_amount']:.2f}"])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=bill-{sale_id}.csv"},
    )