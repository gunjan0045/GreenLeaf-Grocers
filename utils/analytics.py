from datetime import date, datetime, timedelta

import pandas as pd
import plotly.express as px

from database.db import connect_db


def parse_report_dates(start_date=None, end_date=None, today=None):
    today = today or date.today()

    def parse(value, fallback):
        if not value:
            return fallback
        try:
            parsed = datetime.strptime(value, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            raise ValueError("Dates must use YYYY-MM-DD format.") from None
        if parsed.isoformat() != value:
            raise ValueError("Dates must use YYYY-MM-DD format.")
        return parsed

    end = parse(end_date, today)
    start = parse(start_date, end - timedelta(days=29))
    if start > end:
        raise ValueError("Start date must be on or before end date.")
    return start, end


def build_admin_dashboard_data(database_path):
    today = date.today()
    week_start = today - timedelta(days=6)
    connection = connect_db(database_path)
    try:
        today_totals = connection.execute(
            "SELECT COUNT(*) AS bill_count, COALESCE(SUM(total_amount), 0) AS revenue "
            "FROM sales WHERE sale_date = ?",
            (today.isoformat(),),
        ).fetchone()
        low_stock = connection.execute(
            """SELECT product_id, name, stock_qty, reorder_level FROM products
               WHERE is_active = 1 AND stock_qty <= reorder_level
               ORDER BY stock_qty, name LIMIT 5"""
        ).fetchall()
        low_stock_count = connection.execute(
            "SELECT COUNT(*) FROM products WHERE is_active = 1 AND stock_qty <= reorder_level"
        ).fetchone()[0]
        expiry_limit = (today + timedelta(days=15)).isoformat()
        near_expiry = connection.execute(
            """SELECT product_id, name, category, expiry_date FROM products
               WHERE is_active = 1 AND expiry_date >= ? AND expiry_date <= ?
               ORDER BY expiry_date, name LIMIT 5""",
            (today.isoformat(), expiry_limit),
        ).fetchall()
        expiring_count = connection.execute(
            """SELECT COUNT(*) FROM products WHERE is_active = 1
               AND expiry_date >= ? AND expiry_date <= ?""",
            (today.isoformat(), expiry_limit),
        ).fetchone()[0]
        week_sales = connection.execute(
            """SELECT sale_date, SUM(total_amount) AS revenue
               FROM sales WHERE sale_date >= ? AND sale_date <= ?
               GROUP BY sale_date ORDER BY sale_date""",
            (week_start.isoformat(), today.isoformat()),
        ).fetchall()
    finally:
        connection.close()

    revenue_by_day = {row["sale_date"]: float(row["revenue"]) for row in week_sales}
    chart_data = [
        {
            "day": week_start + timedelta(days=offset),
            "revenue": revenue_by_day.get(
                (week_start + timedelta(days=offset)).isoformat(), 0
            ),
        }
        for offset in range(7)
    ]
    chart = px.line(chart_data, x="day", y="revenue", markers=True, labels={
        "day": "Date", "revenue": "Revenue (₹)",
    })
    chart.update_traces(
        line_color="#477a5b",
        marker_color="#477a5b",
        hovertemplate="%{x}<br>₹%{y:,.2f}<extra></extra>",
    )
    chart.update_layout(
        height=250,
        margin={"l": 10, "r": 10, "t": 10, "b": 10},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": "DM Sans, sans-serif", "color": "#52645a"},
        showlegend=False,
    )
    chart.update_xaxes(type="date", tickformat="%d %b")
    chart.update_yaxes(tickprefix="₹", tickformat=",.2f")
    chart_html = chart.to_html(
        full_html=False,
        include_plotlyjs="cdn",
        config={
            "responsive": True,
            "displayModeBar": True,
            "displaylogo": False,
            "scrollZoom": True,
            "doubleClick": "reset",
        },
    )
    return {
        "today_revenue": float(today_totals["revenue"]),
        "bills_today": int(today_totals["bill_count"]),
        "low_stock_count": int(low_stock_count),
        "expiring_count": int(expiring_count),
        "low_stock": [dict(row) for row in low_stock],
        "near_expiry": [dict(row) for row in near_expiry],
        "revenue_chart": chart_html,
    }


def build_cashier_dashboard_data(database_path, user_id):
    today = date.today().isoformat()
    connection = connect_db(database_path)
    try:
        totals = connection.execute(
            "SELECT COUNT(*) AS bill_count, COALESCE(SUM(total_amount), 0) AS revenue "
            "FROM sales WHERE user_id = ? AND sale_date = ?",
            (user_id, today),
        ).fetchone()
        recent_bills = connection.execute(
            """SELECT sale_id, bill_no, sale_date, sale_time, total_amount,
                      payment_method, payment_status FROM sales
               WHERE user_id = ? ORDER BY sale_date DESC, sale_time DESC, sale_id DESC LIMIT 5""",
            (user_id,),
        ).fetchall()
    finally:
        connection.close()
    return {
        "bills_today": int(totals["bill_count"]),
        "revenue_today": float(totals["revenue"]),
        "recent_bills": [dict(bill) for bill in recent_bills],
    }


def build_report_data(
    database_path,
    start_date=None,
    end_date=None,
    chart_metric="revenue",
    include_charts=True,
):
    today = date.today()
    start, end = parse_report_dates(start_date, end_date, today)
    if chart_metric not in {"revenue", "quantity"}:
        chart_metric = "revenue"

    connection = connect_db(database_path)
    try:
        sales = pd.read_sql_query(
            """SELECT sale_id, sale_date, total_amount FROM sales
               WHERE sale_date >= ? AND sale_date <= ? ORDER BY sale_date""",
            connection,
            params=(start.isoformat(), end.isoformat()),
        )
        items = pd.read_sql_query(
            """SELECT sales.sale_date, products.product_id, products.name,
                      products.category, sale_items.quantity, sale_items.price
               FROM sale_items
               JOIN sales ON sales.sale_id = sale_items.sale_id
               JOIN products ON products.product_id = sale_items.product_id
               WHERE sales.sale_date >= ? AND sales.sale_date <= ?""",
            connection,
            params=(start.isoformat(), end.isoformat()),
        )
        products = pd.read_sql_query(
            """SELECT product_id, name, category, stock_qty, reorder_level, expiry_date
               FROM products WHERE is_active = 1 ORDER BY name""",
            connection,
        )
        slow_sales = pd.read_sql_query(
            """SELECT sale_items.product_id, SUM(sale_items.quantity) AS units_sold
               FROM sale_items JOIN sales ON sales.sale_id = sale_items.sale_id
               WHERE sales.sale_date >= ? AND sales.sale_date <= ?
               GROUP BY sale_items.product_id""",
            connection,
            params=((today - timedelta(days=29)).isoformat(), today.isoformat()),
        )
    finally:
        connection.close()

    sales["total_amount"] = pd.to_numeric(sales["total_amount"], errors="coerce").fillna(0)
    sales["day"] = pd.to_datetime(sales["sale_date"], errors="coerce").dt.strftime("%Y-%m-%d")
    sales["month"] = pd.to_datetime(sales["sale_date"], errors="coerce").dt.to_period("M").astype(str)
    items["quantity"] = pd.to_numeric(items["quantity"], errors="coerce").fillna(0)
    items["price"] = pd.to_numeric(items["price"], errors="coerce").fillna(0)
    items["line_revenue"] = items["quantity"] * items["price"]
    items["day"] = pd.to_datetime(items["sale_date"], errors="coerce").dt.strftime("%Y-%m-%d")
    items["month"] = pd.to_datetime(items["sale_date"], errors="coerce").dt.to_period("M").astype(str)

    daily = sales.groupby("day", as_index=False).agg(
        revenue=("total_amount", "sum"), bill_count=("sale_id", "count")
    )
    daily_quantity = items.groupby("day", as_index=False)["quantity"].sum()
    daily = daily.merge(daily_quantity, on="day", how="left").fillna({"quantity": 0})
    daily["bill_count"] = daily["bill_count"].astype(int)
    daily["quantity"] = daily["quantity"].astype(int)

    monthly = sales.groupby("month", as_index=False).agg(
        revenue=("total_amount", "sum"), bill_count=("sale_id", "count")
    )
    monthly_quantity = items.groupby("month", as_index=False)["quantity"].sum()
    monthly = monthly.merge(monthly_quantity, on="month", how="left").fillna({"quantity": 0})
    monthly["bill_count"] = monthly["bill_count"].astype(int)
    monthly["quantity"] = monthly["quantity"].astype(int)

    top_products = items.groupby(
        ["product_id", "name", "category"], as_index=False
    ).agg(quantity=("quantity", "sum"), revenue=("line_revenue", "sum"))
    top_products = top_products.sort_values(
        ["quantity", "revenue", "name"], ascending=[False, False, True]
    ).head(10)

    category_share = items.groupby("category", as_index=False).agg(
        revenue=("line_revenue", "sum"), quantity=("quantity", "sum")
    )
    item_revenue = float(category_share["revenue"].sum()) if not category_share.empty else 0.0
    category_share["share_pct"] = (
        category_share["revenue"] / item_revenue * 100 if item_revenue else 0.0
    )
    category_share = category_share.sort_values("revenue", ascending=False)

    products["stock_qty"] = pd.to_numeric(products["stock_qty"], errors="coerce").fillna(0)
    products["reorder_level"] = pd.to_numeric(products["reorder_level"], errors="coerce").fillna(0)
    low_stock = products[products["stock_qty"] <= products["reorder_level"]].copy()
    low_stock = low_stock.sort_values(["stock_qty", "name"])

    expiry_limit = (today + timedelta(days=15)).isoformat()
    near_expiry = products[
        products["expiry_date"].notna()
        & (products["expiry_date"] >= today.isoformat())
        & (products["expiry_date"] <= expiry_limit)
    ].copy().sort_values(["expiry_date", "name"])

    slow_moving = products.merge(slow_sales, on="product_id", how="left")
    slow_moving["units_sold"] = pd.to_numeric(
        slow_moving["units_sold"], errors="coerce"
    ).fillna(0).astype(int)
    slow_moving = slow_moving[slow_moving["units_sold"] < 5].sort_values(
        ["units_sold", "name"]
    )

    total_revenue = float(sales["total_amount"].sum())
    bill_count = int(len(sales))
    units_sold = int(items["quantity"].sum())
    current_stock = float(products["stock_qty"].sum())
    top_category_share = float(category_share.iloc[0]["share_pct"]) if not category_share.empty else 0.0
    kpis = {
        "total_revenue": total_revenue,
        "average_bill": total_revenue / bill_count if bill_count else 0.0,
        "stock_turnover": units_sold / current_stock if current_stock else 0.0,
        "low_stock_count": int(len(low_stock)),
        "top_category_share": top_category_share,
    }

    chart_html = ""
    category_chart_html = ""
    if include_charts:
        chart_column = "revenue" if chart_metric == "revenue" else "quantity"
        chart_label = "Revenue (₹)" if chart_metric == "revenue" else "Quantity sold"
        chart_days = pd.DataFrame(
            {"day": pd.date_range(start=start, end=end, freq="D")}
        )
        daily_chart_data = daily.copy()
        daily_chart_data["day"] = pd.to_datetime(daily_chart_data["day"])
        chart_days = chart_days.merge(
            daily_chart_data[["day", chart_column]],
            on="day",
            how="left",
        )
        chart_days[chart_column] = chart_days[chart_column].fillna(0)
        figure = px.bar(
            chart_days,
            x="day",
            y=chart_column,
            labels={"day": "Date", chart_column: chart_label},
        )
        figure.update_layout(
            height=330,
            margin={"l": 12, "r": 12, "t": 16, "b": 12},
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font={"family": "DM Sans, sans-serif", "color": "#52645a"},
            showlegend=False,
        )
        figure.update_xaxes(
            type="date",
            tickformat="%d %b",
            range=[start.isoformat(), (end + timedelta(days=1)).isoformat()],
            rangeslider={"visible": True, "thickness": 0.08},
            rangeselector={
                "buttons": [
                    {"count": 7, "label": "7d", "step": "day", "stepmode": "backward"},
                    {"count": 30, "label": "30d", "step": "day", "stepmode": "backward"},
                    {"count": 90, "label": "90d", "step": "day", "stepmode": "backward"},
                    {"step": "all", "label": "All"},
                ]
            },
        )
        figure.update_traces(
            marker_color="#477a5b",
            hovertemplate=(
                "%{x|%d %b %Y}<br>₹%{y:,.2f}<extra></extra>"
                if chart_metric == "revenue"
                else "%{x|%d %b %Y}<br>%{y}<extra></extra>"
            ),
        )
        if chart_metric == "revenue":
            figure.update_yaxes(tickprefix="₹", tickformat=",.2f")
        chart_html = figure.to_html(
            full_html=False,
            include_plotlyjs="cdn",
            config={
                "responsive": True,
                "displayModeBar": True,
                "displaylogo": False,
                "scrollZoom": True,
                "doubleClick": "reset",
            },
        )
        if not category_share.empty:
            category_figure = px.pie(
                category_share,
                names="category",
                values="revenue",
                hole=0.62,
                color_discrete_sequence=["#477a5b", "#e4ad55", "#cc7658", "#829f71", "#7b9da0"],
            )
            category_figure.update_layout(
                height=300,
                margin={"l": 8, "r": 8, "t": 8, "b": 8},
                paper_bgcolor="rgba(0,0,0,0)",
                font={"family": "DM Sans, sans-serif", "color": "#52645a"},
                legend={"orientation": "h", "y": -0.12},
            )
            category_figure.update_traces(
                hovertemplate="%{label}<br>₹%{value:,.2f}<extra></extra>"
            )
            category_chart_html = category_figure.to_html(
                full_html=False,
                include_plotlyjs=False,
                config={
                    "responsive": True,
                    "displayModeBar": True,
                    "displaylogo": False,
                },
            )

    return {
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": daily.to_dict("records"),
        "monthly": monthly.to_dict("records"),
        "top_products": top_products.to_dict("records"),
        "category_share": category_share.to_dict("records"),
        "low_stock": low_stock.to_dict("records"),
        "near_expiry": near_expiry.to_dict("records"),
        "slow_moving": slow_moving.to_dict("records"),
        "kpis": kpis,
        "alert_counts": {"low_stock": len(low_stock), "near_expiry": len(near_expiry)},
        "chart_metric": chart_metric,
        "chart_html": chart_html,
        "category_chart_html": category_chart_html,
    }