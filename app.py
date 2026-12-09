import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from config import BASE_DIR, CSV_DIR, EXPORT_DIR, STATIC_DIR, TEMPLATES_DIR, get_database_path, get_setting
from database.db import init_db
from routes.auth import router as auth_router
from routes.billing import router as billing_router
from routes.dashboard import router as dashboard_router
from routes.products import router as products_router
from routes.reports import router as reports_router
from utils.currency import format_inr


def shared_template_context(request):
    return {"flash_messages": request.session.pop("flash_messages", [])}


def create_app(database_path: str | Path | None = None) -> FastAPI:
    resolved_database_path = os.path.abspath(str(database_path or get_database_path()))
    os.makedirs(CSV_DIR, exist_ok=True)
    os.makedirs(EXPORT_DIR, exist_ok=True)
    init_db(resolved_database_path)

    application = FastAPI(title="GreenLeaf Grocers")
    application.state.database_path = resolved_database_path
    application.state.templates = Jinja2Templates(
        directory=TEMPLATES_DIR,
        context_processors=[shared_template_context],
    )
    application.state.templates.env.filters["inr"] = format_inr
    application.add_middleware(
        SessionMiddleware,
        secret_key=(get_setting("SECRET_KEY") or get_setting("SESSION_SECRET")
                    or "development-only-change-this-secret"),
        same_site="lax",
    )
    application.state.base_dir = BASE_DIR
    application.state.csv_dir = CSV_DIR
    application.state.export_dir = EXPORT_DIR
    application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    application.include_router(auth_router)
    application.include_router(billing_router)
    application.include_router(dashboard_router)
    application.include_router(products_router)
    application.include_router(reports_router)
    return application


app = create_app()
