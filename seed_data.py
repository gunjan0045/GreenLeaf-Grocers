from datetime import date, datetime, time, timedelta
from decimal import Decimal
import random
import secrets

from werkzeug.security import generate_password_hash

from config import get_database_path
from database.db import connect_db, init_db


PRODUCTS_BY_CATEGORY = {
    "Fruits": ["Fuji Apples", "Green Apples", "Bananas", "Oranges", "Pears", "Grapes", "Strawberries", "Blueberries", "Lemons", "Avocados"],
    "Vegetables": ["Carrots", "Potatoes", "Red Onions", "Garlic", "Tomatoes", "Cucumbers", "Bell Peppers", "Broccoli", "Spinach", "Lettuce"],
    "Dairy": ["Whole Milk", "Oat Milk", "Greek Yogurt", "Cheddar Cheese", "Butter", "Eggs", "Cream", "Cottage Cheese", "Mozzarella", "Sour Cream"],
    "Bakery": ["Sourdough Bread", "Whole Wheat Bread", "Bagels", "Croissants", "Dinner Rolls", "Tortillas", "Baguette", "Muffins", "Pita Bread", "English Muffins"],
    "Beverages": ["Green Tea", "Orange Juice", "Apple Juice", "Sparkling Water", "Still Water", "Ground Coffee", "Cola", "Lemonade", "Coconut Water", "Herbal Tea"],
    "Snacks": ["Almonds", "Peanut Butter", "Trail Mix", "Potato Chips", "Granola Bars", "Pretzels", "Popcorn", "Crackers", "Dark Chocolate", "Dried Mango"],
    "Staples": ["White Rice", "Brown Rice", "Pasta", "Rolled Oats", "All-Purpose Flour", "Olive Oil", "Honey", "Black Beans", "Lentils", "Canned Tomatoes"],
    "Household": ["Dish Soap", "Laundry Detergent", "Paper Towels", "Toilet Tissue", "All-Purpose Cleaner", "Trash Bags", "Sponges", "Hand Soap", "Food Wrap", "Aluminum Foil"],
}
PRODUCT_NAMES = [name for names in PRODUCTS_BY_CATEGORY.values() for name in names]
SUPPLIER_NAMES = [
    "Green Valley Farms", "Sunrise Produce", "Daily Dairy Co.",
    "Market Bakery", "Harvest Pantry",
]
SEED_KEY = "greenleaf-demo-v2"
SALE_COUNT = 650


def seed_database(database_path=None, announce=True):
    resolved_database_path = get_database_path() if database_path is None else str(database_path)
    init_db(resolved_database_path)
    connection = connect_db(resolved_database_path)
    generated_password = None
    try:
        # The marker is committed with the data so a retry never duplicates the batch.
        connection.execute(
            """CREATE TABLE IF NOT EXISTS seed_runs (
                   seed_key TEXT PRIMARY KEY,
                   product_count INTEGER NOT NULL,
                   sale_count INTEGER NOT NULL,
                   completed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
               )"""
        )
        connection.commit()
        connection.execute("BEGIN IMMEDIATE")
        previous_run = connection.execute(
            "SELECT product_count, sale_count FROM seed_runs WHERE seed_key = ?",
            (SEED_KEY,),
        ).fetchone()
        if previous_run:
            result = {
                "products": previous_run["product_count"],
                "sales": previous_run["sale_count"],
            }
            connection.commit()
            if announce:
                print("Seed data already exists; no records were added.")
                print(f"Found {result['products']} products and {result['sales']} sales.")
            return result

        admin = connection.execute(
            "SELECT user_id FROM users WHERE role = 'admin' ORDER BY user_id LIMIT 1"
        ).fetchone()
        if admin is None:
            raise ValueError("Create an admin first with: python -m database.create_admin")
        cashier = connection.execute(
            "SELECT user_id FROM users WHERE username = 'seed-cashier'"
        ).fetchone()
        if cashier is None:
            generated_password = secrets.token_urlsafe(12)
            cursor = connection.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'cashier')",
                ("seed-cashier", generate_password_hash(generated_password)),
            )
            cashier_id = cursor.lastrowid
        else:
            cashier_id = cashier["user_id"]

        supplier_ids = []
        for supplier_name in SUPPLIER_NAMES:
            supplier = connection.execute(
                "SELECT supplier_id FROM suppliers WHERE name = ?", (supplier_name,)
            ).fetchone()
            if supplier is None:
                cursor = connection.execute(
                    "INSERT INTO suppliers (name, phone, email) VALUES (?, ?, ?)",
                    (supplier_name, "555-0100", None),
                )
                supplier_ids.append(cursor.lastrowid)
            else:
                supplier_ids.append(supplier["supplier_id"])

        today = date.today()
        product_ids = []
        product_prices = {}
        for index, (category, names) in enumerate(PRODUCTS_BY_CATEGORY.items()):
            for category_index, name in enumerate(names):
                product_index = index * len(names) + category_index
                reorder_level = 5 + product_index % 5
                stock_qty = 24 + (product_index * 7) % 65
                if category_index == 0:
                    stock_qty = [0, 1, 2, 3][index % 4]
                    reorder_level = 6
                elif category_index == 2 and index < 6:
                    stock_qty = 4
                    reorder_level = 7

                expiry_date = None
                if category_index == 1 and index < 6:
                    expiry_date = (today + timedelta(days=index + 1)).isoformat()
                elif product_index % 13 == 0:
                    expiry_date = (today + timedelta(days=60 + product_index)).isoformat()

                unit_price = Decimal(f"{1.25 + (product_index * 37 % 2400) / 100:.2f}")
                existing_product = connection.execute(
                    """SELECT product_id, unit_price FROM products
                       WHERE name = ? AND category = ? AND is_active = 1
                       ORDER BY product_id LIMIT 1""",
                    (name, category),
                ).fetchone()
                if existing_product:
                    product_id = existing_product["product_id"]
                    unit_price = Decimal(str(existing_product["unit_price"]))
                else:
                    cursor = connection.execute(
                        """INSERT INTO products
                           (name, category, unit_price, stock_qty, reorder_level, expiry_date, supplier_id)
                           VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (
                            name, category, float(unit_price), stock_qty, reorder_level,
                            expiry_date, supplier_ids[product_index % len(supplier_ids)],
                        ),
                    )
                    product_id = cursor.lastrowid
                product_ids.append(product_id)
                product_prices[product_id] = unit_price

        # Reserve one product per category as a slow-moving example.
        slow_product_ids = {
            product_id for product_id, index in zip(product_ids, range(len(product_ids)))
            if index % 10 == 9
        }
        regular_product_ids = [product_id for product_id in product_ids if product_id not in slow_product_ids]

        randomizer = random.Random(2026)
        for _ in range(SALE_COUNT):
            days_ago = randomizer.randrange(180)
            sale_date = today - timedelta(days=days_ago)
            sale_time = time(
                randomizer.randrange(8, 21),
                randomizer.randrange(60),
                randomizer.randrange(60),
            )
            available_ids = product_ids if days_ago >= 30 else regular_product_ids
            item_count = randomizer.randint(2, 5)
            selected_ids = randomizer.sample(available_ids, item_count)
            lines = [(product_id, randomizer.randint(1, 4)) for product_id in selected_ids]
            subtotal = sum(
                (product_prices[product_id] * quantity for product_id, quantity in lines),
                Decimal("0.00"),
            ).quantize(Decimal("0.01"))
            discount = Decimal("0.00")
            if randomizer.random() < 0.12:
                discount = min(Decimal("3.00"), subtotal).quantize(Decimal("0.01"))
            total = (subtotal - discount).quantize(Decimal("0.01"))
            cursor = connection.execute(
                "INSERT INTO sales (sale_date, sale_time, user_id, discount, total_amount) VALUES (?, ?, ?, ?, ?)",
                (sale_date.isoformat(), sale_time.strftime("%H:%M:%S"), cashier_id, float(discount), float(total)),
            )
            sale_id = cursor.lastrowid
            connection.execute(
                "UPDATE sales SET bill_no = ? WHERE sale_id = ?",
                (f"GL-{sale_date.year}-{sale_id:04d}", sale_id),
            )
            connection.executemany(
                "INSERT INTO sale_items (sale_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
                [(sale_id, product_id, quantity, float(product_prices[product_id])) for product_id, quantity in lines],
            )

        connection.execute(
            "INSERT INTO seed_runs (seed_key, product_count, sale_count) VALUES (?, ?, ?)",
            (SEED_KEY, len(PRODUCT_NAMES), SALE_COUNT),
        )
        connection.commit()

        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    result = {"products": len(PRODUCT_NAMES), "sales": SALE_COUNT}
    if announce:
        print(f"Seeded {result['products']} products and {result['sales']} sales.")
        if generated_password:
            print(f"Seed cashier login: seed-cashier / {generated_password}")
    return result


if __name__ == "__main__":
    try:
        seed_database()
    except ValueError as error:
        raise SystemExit(str(error)) from error
