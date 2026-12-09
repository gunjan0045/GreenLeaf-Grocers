import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from database.db import init_db
from routes.auth import router as auth_router
from routes.billing import router as billing_router
from routes.dashboard import router as dashboard_router
from routes.products import router as products_router
from routes.reports import router as reports_router
from utils.currency import format_inr


BASE_DIR = Path(__file__).resolve().parent


def shared_template_context(request):
    return {"flash_messages": request.session.pop("flash_messages", [])}


def create_app(database_path: str | Path | None = None) -> FastAPI:
    resolved_database_path = str(
        database_path or os.environ.get("DATABASE_PATH", BASE_DIR / "database" / "inventory.db")
    )
    init_db(resolved_database_path)

    application = FastAPI(title="GreenLeaf Grocers")
    application.state.database_path = resolved_database_path
    application.state.templates = Jinja2Templates(
        directory=str(BASE_DIR / "templates"),
        context_processors=[shared_template_context],
    )
    application.state.templates.env.filters["inr"] = format_inr
    application.add_middleware(
        SessionMiddleware,
        secret_key=os.environ.get("SESSION_SECRET", "development-only-change-this-secret"),
        same_site="lax",
    )
    application.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
    application.include_router(auth_router)
    application.include_router(billing_router)
    application.include_router(dashboard_router)
    application.include_router(products_router)
    application.include_router(reports_router)
    return application


app = create_app()