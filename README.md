# GreenLeaf Grocers

Phase 1 foundation for the inventory and sales management project.

## Run locally

1. Create and activate a Python virtual environment.
2. Install dependencies with `pip install -r requirements.txt`.
3. Create an admin login with `python -m database.create_admin`.
4. Start the app with `uvicorn app:app --reload` and open `http://127.0.0.1:8000`.

Set `SESSION_SECRET` to a private random value before using the app beyond local development. Set `DATABASE_PATH` to choose a different SQLite file.

## Run tests

Run `pytest -q`. Tests use a temporary SQLite database and do not touch the application database.