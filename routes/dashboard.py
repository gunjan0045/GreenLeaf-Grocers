from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from utils.auth import get_optional_current_user, get_current_user, require_role


router = APIRouter()


@router.get("/")
def home(user: dict | None = Depends(get_optional_current_user)):
    if user is None:
        return RedirectResponse(url="/login", status_code=303)
    destination = "/admin" if user["role"] == "admin" else "/cashier"
    return RedirectResponse(url=destination, status_code=303)


@router.get("/admin", name="admin_dashboard")
def admin_dashboard(
    request: Request,
    user: dict = Depends(require_role("admin")),
):
    return request.app.state.templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"user": user, "dashboard_title": "Admin Dashboard"},
    )


@router.get("/cashier", name="cashier_dashboard")
def cashier_dashboard(
    request: Request,
    user: dict = Depends(require_role("cashier")),
):
    return request.app.state.templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"user": user, "dashboard_title": "Cashier Dashboard"},
    )