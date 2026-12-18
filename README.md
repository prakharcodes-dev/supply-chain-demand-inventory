# Supply Chain Demand & Inventory Optimization System

A local planning workspace for exploring sales, comparing demand forecasts and calculating inventory recommendations. Upload daily demand data or start with the bundled UCI retail sample.

For upload formatting and the “Missing columns: demand” error, see the [development upload guide](docs/DATA_UPLOAD_GUIDE.md).
For the application review and mapping decisions, see the [application audit](docs/APPLICATION_AUDIT.md) and [verification results](docs/AUDIT_RESULTS.md).

## Features

- CSV and Excel ingestion, validation reports, processed CSV export and data preview
- Historical, weekly, monthly, product and category charts
- Product-level naive, moving average, linear regression and random forest forecasts
- Chronological validation, MAE, RMSE, MAPE and WAPE comparison
- Safety stock, reorder point, EOQ, stockout indicators and recommendations
- Configurable forecast horizon, lead time, service level, costs and stock
- SQLite persistence and interactive React charts

## Requirements and setup

Install Python 3.12 and Node.js 20 or newer. From the project root in PowerShell:

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    cd frontend
    npm install
    cd ..

Start the API in one terminal.

    .\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --port 8000

Start the interface in another terminal.

    cd frontend
    npm run dev

Open http://127.0.0.1:5173. The interactive API reference is at http://127.0.0.1:8000/docs. On macOS or Linux use `.venv/bin/python` in place of the Windows interpreter path.

## Using the workspace

The overview loads the bundled sample on startup. Use Upload dataset to select a CSV or XLSX file, then review the roles in Data configuration and confirm the mapping. The required roles are date, product identifier and demand. The app recognizes both `units_sold` and `demand` as target names. Dates should use ISO format and demand should be nonnegative units. Invalid rows and exact duplicate normalized rows are removed and counted in Data library. Aggregate transaction lines to daily product totals before upload if identical lines represent separate sales.

Open Forecasts, set the assumptions and select Train and forecast. The highest-demand eligible products are evaluated. Choose a product to inspect its forecast, validation metrics and held-out test metrics. Expand Product stock overrides to enter actual stock and run again. Inventory shows quantities, risk indicators, reasons and input sources. Mapped stock, lead time and costs are used when available. Configured defaults are illustrative assumptions.

## Dataset

The sample is derived from Daqing Chen's [UCI Online Retail dataset](https://archive.ics.uci.edu/dataset/352/online+retail), DOI [10.24432/C5BW33](https://doi.org/10.24432/C5BW33), distributed under CC BY 4.0. The original workbook has 541,909 transaction lines from December 2010 through December 2011. Its columns are InvoiceNo, StockCode, Description, Quantity, InvoiceDate, UnitPrice, CustomerID and Country.

The bundled sample aggregates positive, non-cancelled sales by date, stock code and country for the 12 highest-volume stock codes. It contains 3,657 daily-market rows. Quantity is the demand target. Country serves as the sample category. Returns, cancellations and unsold days are excluded from the source aggregation. Forecasting treats absent days as missing observations. The source contains no stock balances, lead times, ordering costs or holding costs. Those are user assumptions.

To rebuild the sample, download the [official archive](https://archive.ics.uci.edu/static/public/352/online+retail.zip), extract it into `data/extracted`, then run `python scripts/build_sample.py` using the project environment. The raw archive is optional and excluded from Git. The processed sample is included for offline use.

## Architecture

    frontend/src/             React interface and Recharts visualizations
    backend/app/              FastAPI routes and request validation
    backend/services/data.py   Ingestion and exploratory summaries
    backend/services/features.py  Lag and calendar features
    backend/services/models.py    Linear regression and regression forest
    backend/services/forecast.py  Training, evaluation and prediction
    backend/services/inventory.py Inventory calculations
    backend/database/         SQLite persistence
    data/sample.csv           Bundled attributed sample
    tests/                    Automated tests

The interface uses Vite's development proxy for API requests. SQLite creates `data/app.db` on startup. Dataset IDs are returned by the API. The model implementations use NumPy least squares and bootstrapped regression trees with random feature selection, bounded depth and candidate split limits. They run locally without a GPU. The lightweight implementations and standard-library SQLite replace optional native scikit-learn and SQLAlchemy dependencies for compatibility with restricted Windows environments.

## Forecasting

Each product is resampled daily. The first 60% of days train the models, the next 20% select the model and the final 20% test it. Products need at least 28 calendar days and 20 observed days, with observations in each scoring period. Regression features include one-day and seven-day lags, seven-day and fourteen-day rolling means, weekday and month. Missing targets are excluded from fitting and scoring. Past values are carried forward for lag features. The model with lowest validation MAE is refit on the full series. Predictions are clipped at zero. The naive model repeats the last value and moving average recursively uses seven days.

MAE is mean absolute error. RMSE penalizes larger errors. MAPE excludes zero actuals and is undefined if all actuals are zero. WAPE divides total absolute error by total absolute demand and is undefined when that denominator is zero. Undefined values appear as a dash.

## Inventory formulas

- Forecast daily rate is the mean of the forecast horizon.
- Average daily demand and demand standard deviation come from the historical daily series.
- Lead-time demand = forecast daily rate × lead days.
- Safety stock = normal service-level quantile × historical demand standard deviation × √lead days.
- Reorder point = lead-time demand + safety stock.
- EOQ = √(2 × forecast daily rate × 365 × ordering cost / annual holding cost per unit).
- Reorder now when stock is at or below the reorder point and forecast demand is positive. Recommended quantity is the ceiling of the greater of EOQ and the gap to the reorder point.
- High risk means stock is below lead-time demand. Elevated risk means stock is at or below the reorder point. Excess is flagged when stock exceeds the reorder point plus EOQ and the horizon forecast.

The safety calculation assumes independent daily demand and fixed lead time. EOQ assumes stable demand and costs. Risk labels are operational indicators, not calibrated probabilities. Lead-time demand extrapolates the forecast rate when lead time exceeds the forecast horizon. Inventory position should include open orders and backorders in a production system.

## API

| Method | Route | Purpose |
| --- | --- | --- |
| GET | /api/health | Service status |
| POST | /api/sample | Load bundled data |
| POST | /api/datasets/inspect | Inspect multipart file field `file` |
| POST | /api/datasets | Confirm multipart `file` and JSON string `mapping` |
| GET | /api/datasets/{id} | Validation and overview |
| GET | /api/datasets/{id}/download | Processed CSV |
| POST | /api/run | Train models and calculate recommendations |

For /api/run send JSON with `dataset_id` and optional `horizon`, `product_limit`, `lead_days`, `service`, `ordering_cost`, `holding_cost`, `default_stock` and `stock` (a product ID to stock mapping).

## Tests and build

    .\.venv\Scripts\python.exe -m pytest -q
    cd frontend
    npm run build

The tests cover cleaning, Excel parsing, features, model fitting, metrics, inventory calculations and API workflow. The frontend build produces static assets in `frontend/dist`.

## Limitations and future work

The app is designed for local demonstration. Missing sales days are treated as zero, which can misrepresent closures or stockouts. Product launch dates are inferred from first observed sales. Validation uses one holdout period and model selection can overfit it. Forecasts are limited to the selected top products. Exact duplicate removal may discard legitimate identical aggregate rows. Uploads are limited to 20 MB. Future work includes rolling backtests, uncertainty intervals, explicit availability and lead-time history, purchase orders, authentication, deployment infrastructure and production-grade job scheduling.
