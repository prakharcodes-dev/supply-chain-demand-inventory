# Supply Chain Demand & Inventory Optimization

A local-first planning application for forecasting product demand and turning forecasts into transparent inventory decisions. It trains real models, compares them on chronological data and saves reusable model state and results.

## Architecture

```mermaid
flowchart LR
  UI[React / Recharts] --> API[FastAPI]
  API --> Jobs[Single-process job queue]
  Jobs --> ML[Forecast and backtesting]
  ML --> Inventory[Inventory rules]
  API --> DB[(SQLite or PostgreSQL)]
  Jobs --> DB
  Inventory --> DB
```

React, Vite and Tailwind provide the interface. FastAPI serves the API. Python, pandas and NumPy implement the data and forecasting pipeline. SQLite is the default store. PostgreSQL is optional.

## Local setup

Install Python 3.12 and Node.js 20 or newer. From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci --prefix frontend
```

Start the API in one terminal:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --port 8000
```

Start the frontend in another:

```powershell
cd frontend
npm run dev
```

Open http://127.0.0.1:5173. API documentation is at http://127.0.0.1:8000/docs. On macOS or Linux use `.venv/bin/python`.

## Using the application

1. Start with the bundled UCI sample or upload a CSV/XLSX file.
2. SupplyIQ identifies date, product, historical demand, location, and inventory columns from common names and values. Review the short interpretation summary; open column matches only when a field needs attention.
3. Choose how to handle missing stock and confirm. SupplyIQ keeps warehouse/location series separate and combines repeated same-day demand rows safely.
4. Review the overview and validation report, then train a forecast. Unknown stock produces an insufficient-information recommendation.
5. Open Forecasts, choose a horizon and start a training job. The dashboard displays the saved results when the job completes.
6. Inspect model comparisons, held-out actuals and predictions, and inventory recommendations. Export processed data or inventory results from the relevant page.
7. Data library lists saved workspaces and can restore their latest results.

## Data and preparation

The bundled `data/sample.csv` contains 3,657 daily-market rows for 12 stock codes from the [UCI Online Retail dataset](https://archive.ics.uci.edu/dataset/352/online+retail), DOI [10.24432/C5BW33](https://doi.org/10.24432/C5BW33), CC BY 4.0. It aggregates positive non-cancelled transactions by date, product and country. Country is used as category. The original workbook has 541,909 rows. The sample contains no inventory, lead times or costs.

Rebuild it by extracting the [official archive](https://archive.ics.uci.edu/static/public/352/online+retail.zip) into `data/extracted` and running `python scripts/build_sample.py` in the project environment.

Required roles are `date`, `product_id` and `demand` (also recognized as `units_sold`). Optional roles include category, supplier, price, inventory, lead time, ordering cost, annual holding cost, incoming orders, backorders, available inventory and unit cost. Transaction ID, status and type can be mapped. Column names are normalized for detection and users confirm the mapping.

Cancelled and returned transactions with recognized mapped statuses/types are excluded. Negative quantities are removed, never converted to positive sales. Invalid dates, missing IDs and invalid demand are removed. Exact duplicate source rows are removed; distinct source rows for a product and date are summed. Map transaction IDs if identical lines represent distinct transactions. Weekly and monthly summaries use calendar periods. The overview flags rows above the 99th percentile without removing them.

Missing days are unknown observations. Past values are carried forward for lag features only. Missing targets are excluded from fitting and scoring. Observed zero demand remains zero. Sales can understate demand during stockouts.

## Forecasting and evaluation

Models include naive, seven-day seasonal naive, seven-day moving average, simple exponential smoothing, linear regression, a 40-tree regression forest and ridge regression. Croston SBA is evaluated when the initial training period has complete observations, recorded zeros and at least two positive values. The forest uses bootstrapping, random feature selection and bounded tree depth. The smoothing parameter is selected on training data.

Regression features include one- and seven-day lags, trailing seven- and fourteen-day averages, weekday and month. Ridge adds cyclic calendar features and training-only scaling. Price, supplier and inventory are not used as forecasting features. Future prices are unknown.

The final 20% of each daily series is held out for testing. Up to three expanding-window origins within the preceding 80% select the model by MAE. Each origin forecasts recursively and uses the same observed dates for every candidate. The selected model is refit on the available full history for future predictions. At least 28 calendar days, 20 observed days and usable scoring windows are required. Sparse products can be skipped with reasons.

MAE and RMSE measure absolute error. WAPE divides absolute error by absolute actual demand. MAPE excludes zero actuals. Undefined percentage metrics are null. Bias is mean predicted minus actual demand. Metrics include observation counts. The dashboard also reports scores for the requested forecast horizon within the holdout and pooled observed product-days. See the [Phase 2 report](docs/PHASE2_REPORT.md) for measured results and [previous evaluation](docs/SAMPLE_EVALUATION.md) for the earlier report.

Models are stored as versioned JSON state in the database with training dates, parameters, metrics and dataset identity. The forecast endpoint loads that state without retraining. A new horizon reuses the saved model for the same dataset and product. No calibrated prediction intervals are provided.

## Inventory and risk

Inventory position = on hand + incoming orders − backorders. If either incoming or backorders is unknown, position stays unknown and the application labels decisions based on on-hand stock as provisional. Incoming orders may arrive too late to prevent a stockout.

Expected lead demand sums the forecast over lead days, extrapolating the mean rate beyond the horizon. Safety stock = service-level normal quantile × √(lead days × demand variance + daily demand rate² × lead-time variance). Safety stock and reorder point are withheld when fewer than 30 observed days or less than 50% calendar coverage are available. Lead-time variance is estimated from at least three distinct dated observations when available, otherwise treated as zero. The formula assumes independent demand and lead time.

ROP = expected lead demand + safety stock. EOQ = √(2 × annual demand × ordering cost / annual holding cost per unit). Annual demand uses the forecast daily rate × 365. Costs and service level must use consistent units. Reorder quantities are rounded up. Default costs and lead time are assumptions when source values are absent.

Risk is rule-based. Critical means planning stock is at or below zero with expected demand, high means below lead demand, medium means at or below ROP, and low means above ROP. Unknown stock yields unknown risk. Exposure is the positive shortfall against lead demand. Coverage uses the forecast daily rate. Inventory value is shown only with a mapped unit cost. These categories are not probabilities.

## API

| Method | Route | Purpose |
|---|---|---|
| GET | /api/health | Service status |
| GET | /api/workspace | Restore active dataset and result |
| GET | /api/datasets | List saved workspaces |
| POST | /api/datasets/inspect | Inspect multipart file |
| POST | /api/datasets | Upload file, JSON mapping and missing_inventory_policy |
| POST | /api/datasets/{id}/activate | Restore a saved workspace |
| POST | /api/sample | Load the bundled sample |
| GET | /api/datasets/{id}/download | Processed CSV |
| GET | /api/datasets/{id}/adjustments.csv | Source adjustment ledger |
| GET | /api/datasets/{id}/results.csv | Inventory results CSV |
| GET | /api/datasets/{id}/forecasts.csv | Daily forecasts CSV |
| POST | /api/jobs | Submit a training job |
| GET | /api/jobs/{id} | Job status and results |
| POST | /api/run | Synchronous compatibility endpoint |
| GET | /api/models/{id} | Model metadata |
| GET | /api/models/{id}/forecast?horizon=14 | Load model and predict |

Jobs use one worker thread and persist status. Identical requests reuse existing jobs. Interrupted jobs are marked failed on restart and can be resubmitted. This is intended for one application instance.

## Storage and deployment

The default SQLite database is `data/app.db`. Set `SUPPLY_DB` to change its path. Set `DATABASE_URL` to a PostgreSQL connection URI to use the optional PostgreSQL adapter. Keep connection credentials in environment variables.

For a Render Web Service on branch `master`, use the `render.yaml` blueprint or enter:

```bash
pip install -r requirements.txt && npm ci --prefix frontend && npm run build --prefix frontend
```

Start command:

```bash
uvicorn backend.app.serve:app --host 0.0.0.0 --port $PORT
```

Set `PYTHON_VERSION=3.12.11` and health path `/api/health`. The production entry point serves the built frontend and API from the same origin.

[Render Free](https://render.com/docs/free) has an ephemeral filesystem and can spin down. SQLite and jobs are lost on restart or redeploy. For durable zero-cost demonstrations, a [Neon Free PostgreSQL](https://neon.com/docs/introduction/plans) database is an option. Set its connection URI as `DATABASE_URL` and remain within plan limits. The PostgreSQL adapter requires an actual database to verify. Render's free PostgreSQL expires after 30 days. Paid persistent disks are another option, subject to cost. No paid services are provisioned by this project.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest -q
cd frontend
npm test
npm run build
cd ..
.\.venv\Scripts\python.exe scripts/verify_local.py
```

The integration script uses temporary databases and local ports. It verifies HTTP integration and forecasting. Tests use isolated SQLite databases.

To verify PostgreSQL, set `TEST_DATABASE_URL` in your local environment to a disposable PostgreSQL database, then run `python scripts/verify_postgres.py`. The script creates test records in that database. Keep the connection URI out of source control and chat. A live PostgreSQL run is still required.

Mapped negative and cancelled or returned rows are retained in the validation report adjustment ledger and excluded from the gross-sales target. Large sales are retained for review. Data quality reports show observed, missing and zero days per product. The source workbook audit can be reproduced with `python scripts/audit_retail.py` when the workbook is available.

## Limitations

The app is a single shared planning workspace per instance. Model quality depends on data availability and the chosen horizon. Product selection currently ranks full historical demand. Rolling windows are limited, and there are no calibrated intervals or measured stockout probabilities. Historical sales may be censored by stockouts. Inventory decisions require reliable stock and cost inputs. Multi-instance workers and production operating procedures remain future work.
