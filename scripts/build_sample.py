"""Build the bundled sample from the official UCI workbook."""
from pathlib import Path
import pandas as pd

root = Path(__file__).resolve().parents[1]
source = root / "data/extracted/Online Retail.xlsx"
raw = pd.read_excel(source, dtype={"StockCode": str, "InvoiceNo": str})
sales = raw[(raw.Quantity > 0) & ~raw.InvoiceNo.str.startswith("C", na=False)].copy()
sales["date"] = pd.to_datetime(sales.InvoiceDate).dt.normalize()
sales["product_id"] = sales.StockCode
sales["category"] = sales.Country.fillna("Unknown")
top = sales.groupby("product_id").Quantity.sum().nlargest(12).index
sample = (sales[sales.product_id.isin(top)].groupby(["date","product_id","category"], as_index=False)
          .Quantity.sum().rename(columns={"Quantity":"demand"}))
sample.to_csv(root / "data/sample.csv", index=False)
print(f"Source rows: {len(raw)}; positive sales rows: {len(sales)}; sample rows: {len(sample)}")

