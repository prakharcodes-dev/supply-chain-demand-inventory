# Measured UCI sample backtest

These results were generated from `data/sample.csv` with the current expanding-window pipeline. The final 20% of calendar days were held out. Model selection used up to three expanding origins in the preceding period. Missing targets were excluded. Scores below are held-out results, not selection scores.

| Product | Selected model | Validation MAE | Test observations | Test MAE | Test RMSE | Test WAPE | Test bias |
|---|---|---:|---:|---:|---:|---:|---:|
| 22197 | Random Forest | 87.35 | 65 | 324.79 | 632.43 | 80.52% | −296.23 |
| 23166 | Moving Average | 19.56 | 42 | 29.23 | 45.20 | 111.32% | 6.11 |
| 84077 | Exponential Smoothing | 98.53 | 60 | 166.25 | 623.02 | 66.42% | −141.07 |

All six candidates were evaluated on the same dates for each product. For product 22197, linear regression had a lower held-out MAE of 308.45. For 23166, exponential smoothing had a lower held-out MAE of 24.08. For 84077, the forest had a lower held-out MAE of 157.37. Selection was made before viewing these test scores.

Errors are substantial. Sparse sales, large wholesale orders and unobserved days limit interpretation. These results do not establish business-ready accuracy or realized inventory savings.

Reproduce from the repository root:

    python scripts/evaluate_sample.py

The script prints the full comparison and backtest windows. The pipeline tests can be run with `python -m pytest -q tests/test_pipeline.py`.
