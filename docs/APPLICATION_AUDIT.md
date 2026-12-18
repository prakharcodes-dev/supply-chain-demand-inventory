# Application audit and dataset interpretation

## Scope and evidence

Inspected the React interface, FastAPI routes, data processing, SQLite repository, feature construction, forecasting models, inventory calculations and tests. The requested `supply_chain_test_dataset.csv` was not present in the workspace or the usual Downloads and attachment locations. Its values, semantics and provenance remain unverified. The mapping below describes the proposed schema. Automated mapping tests use explicitly synthetic fixtures. The bundled UCI sample remains available for independent testing.

## Existing functionality

The application already provided CSV/XLSX upload, validation, charts, product forecasts, model comparison and inventory recommendations. SQLite stores processed datasets and their reports. The frontend uses the Vite API proxy.

## Data dictionary

| Source column | Role | Application behavior |
| --- | --- | --- |
| date | Time identifier | Orders and aggregates daily observations |
| product_id | Product identifier | Separates product histories |
| units_sold | Demand target | Historical sales used as the forecasting target |
| category | Descriptive attribute | Used in category summaries |
| unit_price | Potential feature | Retained for inspection, excluded from current models |
| inventory_on_hand | Inventory input | Latest unambiguous observation used for stock planning |
| lead_time_days | Inventory input | Latest positive unambiguous value used for lead time |
| supplier_id | Descriptive attribute | Retained for reporting |
| ordering_cost | Inventory input | Latest positive unambiguous value used for EOQ |
| holding_cost_per_unit_year | Inventory input | Latest positive unambiguous value used for EOQ |

Inventory values may represent end-of-day balances. Their timing cannot be established without source documentation. They are never used to predict same-day sales. Stock overrides take precedence over mapped inventory. Missing or conflicting latest inputs use configured assumptions, with input sources displayed in Inventory. A historical balance can be stale.

## Forecasting and leakage

Models predict sales for each product independently using demand lags of one and seven days, trailing seven- and fourteen-day means, weekday and month. Product identity selects the series. Category, supplier and price are excluded from model features. Future price is unknown without a documented scenario. Inventory and costs are planning inputs.

The first 60% of calendar days train models, the next 20% select the model by MAE, and the final 20% provide a held-out test. Each validation or test forecast is recursive. Training features use only earlier observations. Missing dates are distinguished from recorded zeros. Missing targets are excluded from fitting and scoring. Forward-filled past values provide lag inputs. Future predictions are refit on available history after evaluation.

Daily sales can understate demand during stockouts. Repeated product-date rows are summed. Exact normalized duplicates are removed and reported. Confirm whether repeated source records represent separate transactions before uploading.

## Issues found and changes

- The old upload required `demand` and discarded extra fields, so `units_sold` and inventory inputs were not understood.
- The old pipeline filled all missing dates with zero and used a single holdout for selection and evaluation.
- Inventory used default assumptions even when source fields could have supplied values.
- Mapping now requires confirmation for uploads. Ambiguous matches remain unassigned. Source statistics and mapping roles appear in Data configuration.
- Inventory recommendations now report input sources. Forecast results include validation and test metrics separately.

## Files changed

- `backend/services/schema.py` defines roles, detection and mapping.
- `backend/services/data.py` reads, maps and validates source data.
- `backend/services/forecast.py` handles missing observations and chronological evaluation.
- `backend/app/main.py` exposes inspection, confirmation and mapped inventory inputs.
- `backend/database/store.py` retains mapped fields and inspection reports.
- `frontend/src/DataConfiguration.jsx` and `frontend/src/main.jsx` provide review and results.
- `tests/test_mapping.py` covers mappings, inventory inputs and leakage boundaries.

## Verification and remaining work

Run `python -m pytest -q`, `npm run build` from the frontend directory and `python scripts/verify_local.py` from the root. See [test results](AUDIT_RESULTS.md) for the latest run.

Upload the actual CSV and confirm its column definitions, inventory timing, cost units and whether omitted days mean zero sales or unavailable observations. Validate supplier lead times and stock freshness with the business. Further work includes rolling backtests, stockout-censored demand estimation, scenario-based price features and explicit purchase-order tracking.
