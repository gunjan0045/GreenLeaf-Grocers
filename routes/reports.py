import io

import pandas as pd
from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response

from utils.analytics import build_report_data, parse_report_dates
from utils.auth import require_role


router = APIRouter()
ADMIN = Depends(require_role("admin"))
EXPORTS = {
    "daily": "daily",
    "monthly": "monthly",
    "top-products": "top_products",
    "category-share": "category_share",
    "low-stock": "low_stock",
    "near-expiry": "near_expiry",
    "slow-moving": "slow_moving",
}


@router.get("/reports", name="reports")
def reports(
    request: Request,
    start_date: str | None = None,
    end_date: str | None = None,
    metric: str = "revenue",
    user: dict = ADMIN,
):
    errors = []
    try:
        start, end = parse_report_dates(start_date, end_date)
    except ValueError as error:
        errors.append(str(error))
        start, end = parse_report_dates()
    if metric not in {"revenue", "quantity"}:
        metric = "revenue"
    data = build_report_data(
        request.app.state.database_path,
        start.isoformat(),
        end.isoformat(),
        chart_metric=metric,
    )
    data.update({"user": user, "errors": errors})
    return request.app.state.templates.TemplateResponse(
        request=request,
        name="reports.html",
        context=data,
        status_code=400 if errors else 200,
    )


@router.get("/reports/export.csv", name="reports_export")
def reports_export(
    request: Request,
    report_type: str = "daily",
    start_date: str | None = None,
    end_date: str | None = None,
    user: dict = ADMIN,
):
    if report_type not in EXPORTS:
        return Response("Choose a valid report export type.", status_code=400, media_type="text/plain")
    try:
        start, end = parse_report_dates(start_date, end_date)
    except ValueError as error:
        return Response(str(error), status_code=400, media_type="text/plain")
    data = build_report_data(
        request.app.state.database_path,
        start.isoformat(),
        end.isoformat(),
        include_charts=False,
    )
    output = io.StringIO()
    report_frame = pd.DataFrame(data[EXPORTS[report_type]])
    monetary_columns = {
        "revenue": "revenue_inr",
        "total_amount": "total_amount_inr",
    }
    report_frame = report_frame.rename(
        columns={column: label for column, label in monetary_columns.items() if column in report_frame}
    )
    report_frame.to_csv(output, index=False)
    filename = f"greenleaf-{report_type}-{start.isoformat()}-to-{end.isoformat()}.csv"
    return Response(
        output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )