from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.services.data import sample
from backend.services.forecast import run_product, summarize, for_horizon

def main():
    frame, report = sample()
    products = {}
    for product in ("22197", "23166", "84077"):
        result = run_product(frame[frame.product_id == product], 14, frame.date.max())
        products[product] = result
    output = {p:{key:r[key] for key in
              ("best", "validation_metrics", "metrics", "horizon_metrics", "backtest_windows")}
              for p,r in products.items()}
    full = {p:for_horizon(r,r["split"]["test_days"]) for p,r in products.items()}
    print(json.dumps({"products":output, "aggregate_full_holdout":summarize(full), "aggregate_14_day":summarize(products),
                      "quality":report["quality"]}, indent=2, allow_nan=False))

if __name__ == "__main__":
    main()
