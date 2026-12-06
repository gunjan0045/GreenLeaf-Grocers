from datetime import datetime
import math


def validate_product_data(data: dict):
    errors = []
    name = str(data.get("name", "")).strip()
    category = str(data.get("category", "")).strip()
    expiry_date = str(data.get("expiry_date", "")).strip()
    supplier_value = str(data.get("supplier_id", "")).strip()

    if not name:
        errors.append("Product name is required.")
    if not category:
        errors.append("Category is required.")

    try:
        unit_price = float(data.get("unit_price", ""))
        if not math.isfinite(unit_price) or unit_price < 0:
            raise ValueError
    except (TypeError, ValueError):
        unit_price = None
        errors.append("Unit price must be a non-negative number.")

    stock_qty = _whole_number(data.get("stock_qty", ""), "Stock quantity", errors)
    reorder_level = _whole_number(data.get("reorder_level", ""), "Reorder level", errors)

    if expiry_date:
        try:
            parsed_expiry_date = datetime.strptime(expiry_date, "%Y-%m-%d")
            if parsed_expiry_date.strftime("%Y-%m-%d") != expiry_date:
                raise ValueError
        except ValueError:
            errors.append("Expiry date must use YYYY-MM-DD format.")

    supplier_id = None
    if supplier_value:
        try:
            supplier_id = int(supplier_value)
            if supplier_id < 1:
                raise ValueError
        except ValueError:
            supplier_id = None
            errors.append("Choose a valid supplier.")

    if errors:
        return None, errors

    return {
        "name": name,
        "category": category,
        "unit_price": unit_price,
        "stock_qty": stock_qty,
        "reorder_level": reorder_level,
        "expiry_date": expiry_date or None,
        "supplier_id": supplier_id,
    }, []


def _whole_number(value, label: str, errors: list[str]):
    try:
        text = str(value).strip()
        if not text or not text.isdecimal():
            raise ValueError
        return int(text)
    except (TypeError, ValueError):
        errors.append(f"{label} must be a whole number greater than or equal to zero.")
        return None