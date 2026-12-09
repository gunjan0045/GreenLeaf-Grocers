import os
import sqlite3
from datetime import date
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATABASE = BASE_DIR / "database" / "inventory.db"


def get_database_path() -> str:
    return os.environ.get("DATABASE_PATH", str(DEFAULT_DATABASE))


def connect_db(database_path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(database_path or get_database_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db(database_path: str | Path | None = None) -> None:
    schema = """
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        email TEXT,
        full_name TEXT NOT NULL DEFAULT '',
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK (role IN ('admin', 'cashier'))
    );

    CREATE TABLE IF NOT EXISTS suppliers (
        supplier_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        phone TEXT,
        email TEXT
    );

    CREATE TABLE IF NOT EXISTS products (
        product_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        unit_price REAL NOT NULL CHECK (unit_price >= 0),
        stock_qty INTEGER NOT NULL DEFAULT 0 CHECK (stock_qty >= 0),
        reorder_level INTEGER NOT NULL DEFAULT 0 CHECK (reorder_level >= 0),
        expiry_date TEXT,
        supplier_id INTEGER,
        is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
        FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)
            ON UPDATE CASCADE ON DELETE SET NULL
    );

    CREATE TABLE IF NOT EXISTS sales (
        sale_id INTEGER PRIMARY KEY AUTOINCREMENT,
        sale_date TEXT NOT NULL,
        sale_time TEXT NOT NULL,
        user_id INTEGER NOT NULL,
        discount REAL NOT NULL DEFAULT 0 CHECK (discount >= 0),
        total_amount REAL NOT NULL CHECK (total_amount >= 0),
        FOREIGN KEY (user_id) REFERENCES users(user_id)
            ON UPDATE CASCADE ON DELETE RESTRICT
    );

    CREATE TABLE IF NOT EXISTS sale_items (
        sale_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
        sale_id INTEGER NOT NULL,
        product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        price REAL NOT NULL CHECK (price >= 0),
        FOREIGN KEY (sale_id) REFERENCES sales(sale_id)
            ON UPDATE CASCADE ON DELETE CASCADE,
        FOREIGN KEY (product_id) REFERENCES products(product_id)
            ON UPDATE CASCADE ON DELETE RESTRICT
    );
    """

    with connect_db(database_path) as connection:
        connection.executescript(schema)
        _migrate_users(connection)
        _migrate_sales(connection)


def _migrate_users(connection: sqlite3.Connection) -> None:
    columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(users)")
    }
    if "full_name" not in columns:
        connection.execute(
            "ALTER TABLE users ADD COLUMN full_name TEXT NOT NULL DEFAULT ''"
        )
    if "email" not in columns:
        connection.execute("ALTER TABLE users ADD COLUMN email TEXT")
    connection.execute(
        """CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_unique
           ON users (email COLLATE NOCASE) WHERE email IS NOT NULL AND email <> ''"""
    )


def _migrate_sales(connection: sqlite3.Connection) -> None:
    columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(sales)")
    }
    additions = {
        "bill_no": "TEXT",
        "customer_name": "TEXT",
        "customer_phone": "TEXT",
        "payment_method": "TEXT NOT NULL DEFAULT 'Cash' CHECK (payment_method IN ('Cash', 'UPI', 'Card'))",
        "payment_status": "TEXT NOT NULL DEFAULT 'Paid' CHECK (payment_status IN ('Pending', 'Paid'))",
    }
    for column, definition in additions.items():
        if column not in columns:
            connection.execute(f"ALTER TABLE sales ADD COLUMN {column} {definition}")

    used_numbers = set()
    rows = connection.execute(
        "SELECT sale_id, sale_date, bill_no FROM sales ORDER BY sale_id"
    ).fetchall()
    for row in rows:
        bill_no = row["bill_no"]
        if not bill_no or bill_no in used_numbers:
            date_prefix = row["sale_date"][:4]
            year = date_prefix if len(date_prefix) == 4 and date_prefix.isdigit() else str(date.today().year)
            bill_no = f"GL-{year}-{row['sale_id']:04d}"
            suffix = 1
            while bill_no in used_numbers:
                bill_no = f"GL-{year}-{row['sale_id']:04d}-{suffix}"
                suffix += 1
            connection.execute(
                "UPDATE sales SET bill_no = ? WHERE sale_id = ?",
                (bill_no, row["sale_id"]),
            )
        used_numbers.add(bill_no)

    connection.execute(
        """CREATE UNIQUE INDEX IF NOT EXISTS idx_sales_bill_no_unique
           ON sales (bill_no) WHERE bill_no IS NOT NULL AND bill_no <> ''"""
    )
