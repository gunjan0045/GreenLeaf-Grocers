from getpass import getpass
import re
import sqlite3

from werkzeug.security import generate_password_hash

from config import get_database_path
from database.db import connect_db, init_db


def main() -> None:
    database_path = get_database_path()
    init_db(database_path)
    full_name = input("Admin full name: ").strip()
    email = input("Admin email: ").strip().casefold()
    password = getpass("Admin password: ")

    if not full_name or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or not password:
        print("Enter a full name, valid email, and password.")
        return

    try:
        with connect_db(database_path) as connection:
            connection.execute(
                "INSERT INTO users (username, email, full_name, password_hash, role) VALUES (?, ?, ?, ?, 'admin')",
                (email, email, full_name, generate_password_hash(password)),
            )
        print("Admin account created.")
    except sqlite3.IntegrityError:
        print("That email is already registered. Use a different email.")


if __name__ == "__main__":
    main()
