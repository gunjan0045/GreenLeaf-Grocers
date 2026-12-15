# GreenLeaf Grocers

Inventory and Sales Management System with a role-based dashboard, billing, and analytics. The app uses FastAPI, Jinja2, Bootstrap, SQLite, pandas, and Plotly.

## Features

- Email-based admin/cashier signup and sign-in, hashed passwords, and server-side role checks. New accounts use the normalized email as their sign-in identity.
- All displayed money uses Indian rupees (INR), with Indian digit grouping and two paise decimals.
- Cashier self-registration. Admin self-registration is open to anyone unless you set `ADMIN_SIGNUP_CODE`; an existing admin account can also be created from the command line.
- Admin product add, edit, archive, search, category/low-stock filters, and CSV import. CSV imports keep valid rows and show friendly row-level errors for rejected rows.
- Cashier multi-item billing, discount validation, atomic sale creation and stock deduction, printable receipts, and bill CSV downloads.
- Cashier recent-bills page for reopening receipts. Startup migration adds the new fields to existing sales, assigns legacy bill numbers, and marks historical bills Paid without deleting sales or sale items.
- A safe startup migration adds payment fields to existing sales, assigns legacy bill numbers, and treats historical sales as Paid without dropping bill or item records.
- Cashier-owned recent-bills page for reopening receipts.
- Admin reports with a date range, daily revenue and bill count, monthly trend, top 10 products, category sales share, low stock, products expiring within 15 days, and slow-moving products (fewer than five units sold in 30 days).
- Dashboard KPIs: revenue, average bill, stock turnover, low-stock count, and top category share. Stock turnover is calculated as units sold divided by current active stock on hand.
- Plotly daily chart with revenue/quantity selection and a category-share chart. CSV export is available for report tables.

## Setup on Windows

Run these commands from the project folder in PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:SECRET_KEY = "replace-with-a-private-random-value"
python -m database.create_admin
python seed_data.py
python -m uvicorn app:app --reload --port 8000
```

Open `http://127.0.0.1:8000`. The admin creation command prompts for a full name, email and password; password characters are not shown while typing. The seed command requires an admin to exist, adds 80 catalog products across eight categories and 650 multi-item sales across the previous 180 days, and prints a generated `seed-cashier` login. It preserves existing products/sales, reuses matching active products, and records a seed marker so rerunning it adds no duplicates.

Startup adds an email column/index without deleting existing users. New signups must provide a valid email. Existing accounts whose email is still blank can temporarily continue to sign in with their previous username and password; new email accounts cannot authenticate with an unrelated username.


Set `ADMIN_SIGNUP_CODE` in the same PowerShell session before starting the server if you want to restrict admin self-registration:

```powershell
$env:ADMIN_SIGNUP_CODE = "choose-a-private-owner-code"
python -m uvicorn app:app --reload --port 8000
```

The app uses absolute paths derived from `BASE_DIR` (the folder containing `app.py`). By default the database is `BASE_DIR/greenleaf.db`; the schema is `BASE_DIR/schema.sql`, templates and static files are loaded from their absolute directories, and `BASE_DIR/csv` plus `BASE_DIR/exports` are created at startup. Set `DATABASE_PATH` only when you intentionally want another absolute SQLite file.

If an older `database/inventory.db` is present and the new `greenleaf.db` is still empty, startup copies the old data into the new location once. This keeps existing users, products, and sales available after the path change.

For local development, create an untracked `local_settings.json` beside `app.py` if you do not want to set environment variables:

```json
{
  "SECRET_KEY": "replace-with-a-private-random-value",
  "ADMIN_SIGNUP_CODE": "choose-a-private-owner-code"
}
```

Environment variables take priority over `local_settings.json`. Both `local_settings.json` and all SQLite `*.db` files are ignored by Git.

## PythonAnywhere

Upload the project, install the packages from `requirements.txt` in a PythonAnywhere virtualenv, and set the web app's working directory to the project folder. In the WSGI file, import the FastAPI ASGI application:

```python
from app import app
```

Set `SECRET_KEY` and `ADMIN_SIGNUP_CODE` in PythonAnywhere environment variables (or keep them in the untracked `local_settings.json`). Reload the web app after changing settings. Do not commit secrets or the database file.

## Tests

Run the suite with:

```powershell
python -m pytest -q
```

The test fixture creates a separate SQLite database under pytest's temporary directory. Tests cover login and role access, product CRUD and import validation, billing and stock deduction, reporting calculations/exports, and seed-data examples. A JUnit XML report can be generated with:

```powershell
python -m pytest -q --junitxml=reports/test-results.xml
```

The checked-in run summary is in [reports/test-report.md](reports/test-report.md).

## Screenshots

- Home and role selection: placeholder for `docs/screenshots/home.png`.
- Admin dashboard: placeholder for `docs/screenshots/admin-dashboard.png`.
- Reports and charts: placeholder for `docs/screenshots/reports.png`.
- Cashier billing and receipt: placeholder for `docs/screenshots/billing-receipt.png`.

## Database ER Diagram

```mermaid
erDiagram
	USERS ||--o{ SALES : records
	SUPPLIERS o|--o{ PRODUCTS : supplies
	SALES ||--|{ SALE_ITEMS : contains
	PRODUCTS ||--o{ SALE_ITEMS : appears_in

	USERS {
		int user_id PK
		string username UK
		string email UK
		string full_name
		string password_hash
		string role
	}
	SUPPLIERS {
		int supplier_id PK
		string name
		string phone
		string email
	}
	PRODUCTS {
		int product_id PK
		string name
		string category
		decimal unit_price
		int stock_qty
		int reorder_level
		date expiry_date
		int supplier_id FK
		bool is_active
	}
	SALES {
		int sale_id PK
		date sale_date
		time sale_time
		int user_id FK
		decimal discount
		decimal total_amount
		string bill_no UK
		string customer_name
		string customer_phone
		string payment_method
		string payment_status
	}
	SALE_ITEMS {
		int sale_item_id PK
		int sale_id FK
		int product_id FK
		int quantity
		decimal price
	}
```

## Project Report

### Design

The app keeps HTML rendering in Jinja2 templates, request handling in FastAPI route modules, reusable authentication and analytics in `utils/`, and persistence in SQLite. Sales and sale items use separate tables; billing uses one database transaction so a rejected bill does not leave a partial sale or stock deduction.

### Challenges

The main correctness challenge was preventing overselling when a bill contains multiple products. The billing route validates the requested quantities, starts an immediate SQLite transaction, and only commits after each stock update and sale-item insert succeeds. CSV import validates each row independently, saves valid rows, and reports rejected rows without losing the valid products.

### Learnings

This build demonstrates password hashing, server-side role enforcement, relational constraints, database transactions, pandas group-by analysis, Plotly chart rendering, CSV handling, and isolated pytest fixtures. Analytics and seeded examples are checked against temporary databases so tests do not alter the local app database.
