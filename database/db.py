import sqlite3
import os
import shutil
from datetime import date
from pathlib import Path

from config import DEFAULT_DATABASE as DEFAULT_DATABASE_PATH
from config import SCHEMA_FILE, get_database_path as configured_database_path

DEFAULT_DATABASE = DEFAULT_DATABASE_PATH
LEGACY_DATABASE = os.path.join(os.path.dirname(SCHEMA_FILE), "database", "inventory.db")


def get_database_path() -> str:
    return configured_database_path()


def connect_db(database_path: str | Path | None = None) -> sqlite3.Connection:
    configured_path = str(database_path) if database_path is not None else get_database_path()
    if not os.path.isabs(configured_path):
        configured_path = os.path.join(os.path.dirname(SCHEMA_FILE), configured_path)
    path = Path(os.path.abspath(configured_path))
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db(database_path: str | Path | None = None) -> None:
    resolved_database_path = os.path.abspath(str(database_path or get_database_path()))
    _migrate_legacy_database(resolved_database_path)
    with open(SCHEMA_FILE, encoding="utf-8") as schema_file:
        schema = schema_file.read()

    with connect_db(resolved_database_path) as connection:
        connection.executescript(schema)
        _migrate_users(connection)
        _migrate_sales(connection)


def _migrate_legacy_database(database_path: str) -> None:
    """Move the pre-deployment database into the new BASE_DIR location once."""
    if database_path != os.path.abspath(DEFAULT_DATABASE):
        return
    legacy_path = os.path.abspath(LEGACY_DATABASE)
    if not os.path.isfile(legacy_path) or legacy_path == database_path:
        return

    try:
        with sqlite3.connect(database_path) as target:
            target_tables = {
                row[0]
                for row in target.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            target_counts = {
                table: target.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in ("users", "products", "sales")
                if table in target_tables
            }
    except sqlite3.DatabaseError:
        return

    if any(target_counts.values()):
        return

    try:
        with sqlite3.connect(legacy_path) as legacy:
            source_counts = {
                table: legacy.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in ("users", "products", "sales")
            }
    except sqlite3.DatabaseError:
        return

    if source_counts.get("users", 0) or source_counts.get("products", 0) or source_counts.get("sales", 0):
        shutil.copy2(legacy_path, database_path)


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
