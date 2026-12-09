# GreenLeaf Grocers Test Report

- Run date: 2026-12-06
- Command: `.venv/Scripts/python.exe -m pytest -q --junitxml=reports/test-results.xml`
- Result: 60 passed, 0 failed
- Runtime: 39.88 seconds
- Test database: Each test client uses its own SQLite file under pytest's temporary directory.

## Tests by module

| Module | Passed |
| --- | ---: |
| `tests/test_auth.py` | 16 |
| `tests/test_billing.py` | 16 |
| `tests/test_currency.py` | 2 |
| `tests/test_products.py` | 11 |
| `tests/test_reports.py` | 10 |
| `tests/test_seed_data.py` | 3 |
| `tests/test_sales_migration.py` | 2 |
| **Total** | **60** |

## Warnings

The run passed with two dependency deprecation warnings: one from FastAPI's OpenTelemetry logging integration and one from Starlette's `TestClient` integration with `httpx`. No test failures or application errors were reported.

Machine-readable results: [test-results.xml](test-results.xml).
