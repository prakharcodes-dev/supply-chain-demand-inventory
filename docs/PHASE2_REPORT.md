# Phase 2 evaluation and data quality

## Scope and evidence

The same bundled sample, three products, calendar alignment, expanding validation and final 20% holdout were used for the comparison with the previous report. The requested forecast horizon is 14 days. The full holdout results below reproduce the previous evaluation period. The separate 14-day results use the first 14 calendar days of that holdout. Missing observations are excluded from scoring. Model selection uses validation MAE only.

## Before and after

| Product | Selected model before and after | Previous MAE / RMSE / WAPE | New MAE / RMSE / WAPE |
|---|---|---|---|
| 22197 | Random Forest | 324.79 / 632.43 / 80.52% | 324.79 / 632.43 / 80.52% |
| 23166 | Moving Average | 29.23 / 45.20 / 111.32% | 29.23 / 45.20 / 111.32% |
| 84077 | Exponential Smoothing | 166.25 / 623.02 / 66.42% | 166.25 / 623.02 / 66.42% |

No improvement in the selected full-holdout scores was measured. The added ridge candidate did not win validation for these products. Croston SBA requires observed zeros and was not eligible for these sample series.

| Product | 14-day observed days | MAE | RMSE | WAPE | Bias |
|---|---:|---:|---:|---:|---:|
| 22197 | 12 | 162.51 | 305.49 | 77.69% | -99.78 |
| 23166 | 6 | 15.18 | 16.99 | 64.61% | 9.33 |
| 84077 | 11 | 78.62 | 118.95 | 43.31% | -72.32 |

The pooled 14-day selected result is MAE 100.21, RMSE 209.86, WAPE 62.52%, bias -66.79 across 29 observed product-days. Pooled full-holdout selected results are MAE 193.50, RMSE 543.73, WAPE 76.32% across 167 observed product-days. The 14-day pooled naive baseline has MAE 118.69 and WAPE 74.05%. Moving average has MAE 98.92 and WAPE 61.72%. Linear regression has MAE 98.17 and WAPE 61.25%. The selected approach does not beat every baseline.

Full-holdout baseline MAE for 22197 is 391.57 naive, 316.31 seasonal naive and 308.45 linear. For 23166 it is 25.26 naive and 24.08 exponential smoothing. For 84077 it is 169.93 naive and 157.37 random forest. These comparisons are descriptive and must not be used to retune against the same holdout.

## Data quality

The original UCI workbook contains 541,909 invoice lines, 25,900 distinct invoice numbers and 4,070 stock codes, from 2010-12-01 to 2011-12-09. It contains 5,268 exact duplicate lines, 9,288 lines with a cancellation invoice prefix, 10,624 negative quantities and no zero quantities. Cancellation and negative counts can overlap. Description is missing on 1,454 lines and CustomerID on 135,080. Other source columns have no missing values.

The bundled sample contains 3,657 daily/product/country aggregates for 12 products. It is a top-selling subset constructed from positive non-cancelled source lines. It does not retain invoice identifiers, original returns or stock levels. Source duplicate lines were not removed by the original sample builder. Sample-level counts cannot establish original transaction counts or reconstruct returns.

| Product | Calendar days | Observed days | Missing days | Median observed demand | Largest day |
|---|---:|---:|---:|---:|---:|
| 22197 | 374 | 294 | 80 | 72.5 | 4,314 |
| 23166 | 326 | 125 | 201 | 14 | 74,215 |
| 84077 | 373 | 235 | 138 | 97 | 4,848 |

All three have no recorded zero days. Missing days may represent no sales, missing records or unavailable stock. The application treats them as unknown. Large sales and shifting demand levels make recursive forecasts fragile. For 23166 the observed mean is 624.26, far above the median. For 22197 and 84077 the held-out periods contain large orders that drive underforecasting and RMSE. WAPE can exceed 100% when absolute error exceeds actual demand. MAPE gives small actuals high weight.

## Processing and evaluation

Mapped uploads retain negative and cancelled/returned quantities in a separate adjustment ledger in the validation report. These quantities are excluded from the gross sales target. Review transaction status mappings and business meaning before treating net sales as demand. Exact duplicate source rows are removed; distinct source rows survive even when mapped values match. Identical legitimate source lines require a transaction identifier or upstream review.

The model compares naive, seasonal naive, moving average, simple exponential smoothing, linear regression, random forest and ridge regression. Ridge uses lag, rolling trend and cyclic calendar features with training-only scaling. Croston SBA is evaluated only for an initial fully observed period containing zeros and at least two positive observations. Missing periods interrupt its interval updates. Fixed model settings avoid tuning on the holdout.

Up to three expanding origins within the first 80% select the model. Each candidate uses the same observed dates for a product. The final 20% is used for evaluation. The application reports full-holdout and requested-horizon scores separately. Pooled scores weight observed product-days equally. Model aggregates involving Croston cover only eligible products and have different sample sizes. MAPE excludes zero actuals; WAPE and MAPE are undefined when their denominators are zero.

## Inventory assumptions

Safety stock uses a normal approximation with independent demand and lead-time variation. It is withheld when fewer than 30 observed days or less than 50% calendar coverage are available. This threshold is a conservative planning rule, not statistical calibration. On-hand stock may be used as a provisional proxy when incoming or backorders are unknown. Inventory risk is rule-based and does not establish a stockout probability. Large stock values trigger a review warning.

## Reproduce

    python scripts/audit_retail.py
    python scripts/evaluate_sample.py
    python -m pytest -q

The raw workbook is required for the first command. The evaluation command uses the bundled sample and prints full metrics, validation windows and quality diagnostics.
