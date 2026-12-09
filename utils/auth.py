import sqlite3
from typing import Any

from fastapi import Depends, HTTPException, Request


def get_optional_current_user(request: Request) -> dict[str, Any] | None:
    user_id = request.session.get("user_id")
    if user_id is None:
        return None

    connection = sqlite3.connect(request.app.state.database_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        user = connection.execute(
                "SELECT user_id, username, email, full_name, role FROM users WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    finally:
        connection.close()

    if user is None:
        request.session.clear()
        return None
    return dict(user)


def get_current_user(
    user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> dict[str, Any]:
    if user is None:
        raise HTTPException(status_code=401, detail="Please log in to continue.")
    return user


def require_role(role: str):
    def check_role(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        if user["role"] != role:
            raise HTTPException(status_code=403, detail="You do not have permission to view this page.")
        return user

    return check_role