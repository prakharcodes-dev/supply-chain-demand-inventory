# Development guide · Dataset uploads

## Current application status

The local application supports CSV and XLSX uploads, validation, demand analysis, forecasting and inventory recommendations. The bundled `data/sample.csv` is ready to upload.

## Fix “Missing columns: demand”

The API expects the exact column name `demand`. Check the first row of your file and rename the column containing units sold to `demand`. Column names are case-sensitive. Keep `date` and `product_id` as well.

| Column | Required | Meaning |
| --- | --- | --- |
| date | Yes | Sale date in YYYY-MM-DD format |
| product_id | Yes | Product identifier, preserved as text |
| demand | Yes | Nonnegative units sold |
| category | No | Product category or market |

Example format for development only

    date,product_id,demand,category
    2024-01-01,P001,12,Home
    2024-01-02,P001,15,Home
    2024-01-01,P002,8,Office

These example rows illustrate the format. Use the bundled sample for forecasting, which requires at least 28 calendar days per product.

For the original UCI workbook, map `InvoiceDate` to `date`, `StockCode` to `product_id` and `Quantity` to `demand`. Remove cancelled invoices and nonpositive quantities, then aggregate quantities by date and product. The raw workbook cannot be uploaded directly with its original column names. The repository's `scripts/build_sample.py` demonstrates the transformation.

## Test the current build

1. Start the backend and frontend using the commands in [README](../README.md).
2. Open http://127.0.0.1:5173 and select Upload dataset.
3. Select [the bundled sample](../data/sample.csv).
4. Open Data library to inspect validation results and preview records.
5. Open Forecasts and select Train and forecast.
6. Open Inventory to inspect recommendations. Adjust assumed stock and lead time in Forecasts and run again.

## Validation behavior

- Files must be CSV or XLSX and no larger than 20 MB.
- Invalid dates, missing required values and negative demand are removed.
- Exact duplicate normalized rows are removed. Aggregate transaction data first if identical rows represent distinct sales.
- Missing categories become Uncategorized.
- Data library reports removed rows. Download processed CSV to inspect the cleaned data.

## Development checks

Run from the repository root in PowerShell.

    .\.venv\Scripts\python.exe -m pytest -q
    .\.venv\Scripts\python.exe scripts/verify_local.py

The integration script starts both services on temporary local ports, tests the proxy and stops its own processes.
