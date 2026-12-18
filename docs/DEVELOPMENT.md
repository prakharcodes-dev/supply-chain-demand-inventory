# Development and verification

## Stage 1 · Foundation

Created the frontend configuration, API entry point, SQLite repository, requirements and sample build script. Downloaded the official UCI archive and inspected 541,909 source lines. The sample contains 3,657 rows across 12 products. Both local services started successfully.

Files include `frontend/package.json`, `frontend/vite.config.js`, `backend/app/main.py`, `backend/database/store.py`, `scripts/build_sample.py` and `data/sample.csv`.

## Stage 2 · Data

Implemented CSV and Excel parsing, validation, duplicate removal, preview, export and aggregate summaries in `backend/services/data.py` and API routes. Tests cover cleaning, invalid uploads and Excel parsing.

## Stage 3 · Forecasting

Added `backend/services/features.py`, `models.py` and `forecast.py` for lag features, four forecasting models, chronological evaluation and recursive predictions. Tests exercise feature construction, fitting, forecasts and zero-demand metrics.

## Stage 4 · Inventory

Added `backend/services/inventory.py` for safety stock, reorder point and EOQ. The inventory test checks a known high-risk case.

## Stage 5 · Recommendations

Extended the inventory service with stockout and excess indicators, action labels, quantities and reasons. The API returns product-level recommendations with each run.

## Stage 6 · Interface

Added `frontend/src/main.jsx`, `frontend/src/style.css`, Tailwind and PostCSS configuration. The interface includes data upload, overview charts, forecast settings, model comparisons and inventory recommendations.

## Stage 7 · Verification

`tests/test_system.py` passed all 5 tests. `npm run build` completed successfully with a bundle-size warning. `scripts/verify_local.py` started both services and verified the frontend proxy, sample load and a two-product forecast. This checks HTTP integration; visual browser interaction was not independently verified.

The initial Windows environment blocked native scikit-learn, SQLAlchemy and newer Vite binaries. The final implementation uses NumPy regression, Python regression trees, standard-library SQLite and Vite 4. See the README for setup and limitations.

## Remaining work

Production deployment, rolling backtests, purchase-order integration and calibrated uncertainty estimates remain future enhancements. The application is intended for local demonstration.
