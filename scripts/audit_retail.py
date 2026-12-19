from pathlib import Path
import json
import sys
import pandas as pd

def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "data/extracted/Online Retail.xlsx"
    raw = pd.read_excel(path, dtype={"InvoiceNo":str,"StockCode":str})
    result = {"source_rows":len(raw), "unique_invoices":int(raw.InvoiceNo.nunique()),
              "unique_stock_codes":int(raw.StockCode.nunique()),
              "date_start":str(raw.InvoiceDate.min()), "date_end":str(raw.InvoiceDate.max()),
              "missing_by_column":{c:int(v) for c,v in raw.isna().sum().items()},
              "exact_duplicate_rows":int(raw.duplicated().sum()),
              "cancelled_invoice_rows":int(raw.InvoiceNo.str.startswith("C",na=False).sum()),
              "negative_quantity_rows":int((raw.Quantity < 0).sum()),
              "zero_quantity_rows":int((raw.Quantity == 0).sum())}
    print(json.dumps(result,indent=2))

if __name__ == "__main__":
    main()
