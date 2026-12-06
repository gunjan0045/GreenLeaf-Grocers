import sqlite3

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse
from werkzeug.security import check_password_hash


router = APIRouter()


@router.get("/login", name="login")
def login_page(request: Request, error: str | None = None):
    return request.app.state.templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"error": error},
    )


@router.post("/login", name="login_submit")
def login_submit(request: Request, username: str = Form(), password: str = Form()):
    connection = sqlite3.connect(request.app.state.database_path)
    connection.row_factory = sqlite3.Row
    try:
        user = connection.execute(
            "SELECT user_id, password_hash FROM users WHERE username = ?",
            (username.strip(),),
        ).fetchone()
    finally:
        connection.close()

    if user is None or not check_password_hash(user["password_hash"], password):
        return request.app.state.templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "Username or password is incorrect."},
            status_code=400,
        )

    request.session.clear()
    request.session["user_id"] = user["user_id"]
    return RedirectResponse(url="/", status_code=303)


@router.post("/logout", name="logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)