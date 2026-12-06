from getpass import getpass
import sqlite3

from werkzeug.security import generate_password_hash

from database.db import connect_db, init_db


def main() -> None:
    init_db()
    username = input("Admin username: ").strip()
    password = getpass("Admin password: ")

    if not username or not password:
        print("Username and password cannot be empty.")
        return

    try:
        with connect_db() as connection:
            connection.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'admin')",
                (username, generate_password_hash(password)),
            )
        print("Admin account created.")
    except sqlite3.IntegrityError:
        print("That username already exists. Choose a different username.")


if __name__ == "__main__":
    main()