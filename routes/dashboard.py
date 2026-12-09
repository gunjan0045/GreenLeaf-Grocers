from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from utils.auth import get_optional_current_user, get_current_user, require_role
from utils.analytics import build_admin_dashboard_data, build_cashier_dashboard_data
from config import get_setting


router = APIRouter()


@router.get("/")
def home(request: Request, user: dict | None = Depends(get_optional_current_user)):
    if user is not None:
        destination = "/admin" if user["role"] == "admin" else "/cashier"
        return RedirectResponse(url=destination, status_code=303)
    return request.app.state.templates.TemplateResponse(
        request=request,
        name="home.html",
        context={"admin_signup_enabled": bool(get_setting("ADMIN_SIGNUP_CODE"))},
    )


@router.get("/admin", name="admin_dashboard")
def admin_dashboard(
    request: Request,
    user: dict = Depends(require_role("admin")),
):
    dashboard_data = build_admin_dashboard_data(request.app.state.database_path)
    return request.app.state.templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "user": user,
            "dashboard_title": "Admin Dashboard",
            **dashboard_data,
        },
    )


@router.get("/cashier", name="cashier_dashboard")
def cashier_dashboard(
    request: Request,
    user: dict = Depends(require_role("cashier")),
):
    dashboard_data = build_cashier_dashboard_data(
        request.app.state.database_path,
        user["user_id"],
    )
    return request.app.state.templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "user": user,
            "dashboard_title": "Cashier Dashboard",
            **dashboard_data,
        },
    )
