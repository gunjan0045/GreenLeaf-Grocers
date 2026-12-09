import re
import secrets
import sqlite3

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse
from werkzeug.security import check_password_hash, generate_password_hash
from config import get_setting


router = APIRouter()
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


@router.get("/login", name="login")
def login_page(request: Request, role: str = "cashier", created: str = "", error: str | None = None):
    if role not in {"admin", "cashier"}:
        role = "cashier"
    return request.app.state.templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"error": error, "role": role, "created": created == "1"},
    )


@router.post("/login", name="login_submit")
def login_submit(
    request: Request,
    email: str = Form(default=""),
    password: str = Form(),
    role: str = Form(default="cashier"),
    username: str = Form(default=""),
):
    if role not in {"admin", "cashier"}:
        role = "cashier"
    connection = sqlite3.connect(request.app.state.database_path)
    connection.row_factory = sqlite3.Row
    login_value = (email or username).strip()
    try:
        user = connection.execute(
            """SELECT user_id, password_hash, role FROM users
               WHERE email IS NOT NULL AND lower(email) = lower(?)""",
            (login_value,),
        ).fetchone()
        if user is None:
            user = connection.execute(
                """SELECT user_id, password_hash, role FROM users
                   WHERE username = ? AND (email IS NULL OR email = '')""",
                (login_value,),
            ).fetchone()
    finally:
        connection.close()

    if (
        user is None
        or user["role"] != role
        or not check_password_hash(user["password_hash"], password)
    ):
        return request.app.state.templates.TemplateResponse(
            request=request,
            name="login.html",
            context={
                "error": "Email, password, or account type is incorrect.",
                "role": role,
                "created": False,
            },
            status_code=400,
        )

    request.session.clear()
    request.session["user_id"] = user["user_id"]
    return RedirectResponse(url="/", status_code=303)


@router.get("/signup", name="signup")
def signup_page(request: Request, role: str = "cashier", error: str | None = None):
    if role not in {"admin", "cashier"}:
        role = "cashier"
    return request.app.state.templates.TemplateResponse(
        request=request,
        name="signup.html",
        context={
            "role": role,
            "error": error,
            "admin_signup_enabled": bool(get_setting("ADMIN_SIGNUP_CODE")),
        },
    )


@router.post("/signup", name="signup_submit")
def signup_submit(
    request: Request,
    full_name: str = Form(),
    email: str = Form(),
    password: str = Form(),
    confirm_password: str = Form(),
    role: str = Form(default="cashier"),
    admin_code: str = Form(default=""),
):
    full_name = full_name.strip()
    email = email.strip().casefold()
    error = None
    if role not in {"admin", "cashier"}:
        error = "Choose a valid account type."
    elif not full_name:
        error = "Please enter your full name."
    elif len(full_name) > 100:
        error = "Full name must be 100 characters or fewer."
    elif not EMAIL_PATTERN.fullmatch(email):
        error = "Enter a valid email address."
    elif len(password) < 8:
        error = "Password must be at least 8 characters."
    elif password != confirm_password:
        error = "Passwords do not match."
    elif role == "admin":
        configured_code = get_setting("ADMIN_SIGNUP_CODE")
        if not configured_code or not secrets.compare_digest(admin_code, configured_code):
            error = "Admin registration code is missing or incorrect. Ask the system owner for access."

    if error:
        return request.app.state.templates.TemplateResponse(
            request=request,
            name="signup.html",
            context={
                "role": role if role in {"admin", "cashier"} else "cashier",
                "error": error,
                "admin_signup_enabled": bool(get_setting("ADMIN_SIGNUP_CODE")),
                "full_name": full_name,
                "email": email,
            },
            status_code=400,
        )

    connection = sqlite3.connect(request.app.state.database_path)
    try:
        connection.execute(
            "INSERT INTO users (username, email, full_name, password_hash, role) VALUES (?, ?, ?, ?, ?)",
            (email, email, full_name, generate_password_hash(password), role),
        )
        connection.commit()
    except sqlite3.IntegrityError:
        return request.app.state.templates.TemplateResponse(
            request=request,
            name="signup.html",
            context={
                "role": role,
                "error": "That email address is already registered. Use another email.",
                "admin_signup_enabled": bool(get_setting("ADMIN_SIGNUP_CODE")),
                "full_name": full_name,
                "email": email,
            },
            status_code=400,
        )
    finally:
        connection.close()

    return RedirectResponse(url=f"/login?role={role}&created=1", status_code=303)


@router.post("/logout", name="logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/", status_code=303)
