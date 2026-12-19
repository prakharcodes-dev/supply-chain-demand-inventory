import math
import pandas as pd

def adjustments(frame, dates, quantities, excluded):
    records = []
    for index in frame.index[excluded | (quantities < 0)]:
        row = frame.loc[index]
        date, quantity = dates.loc[index], quantities.loc[index]
        def value(key):
            item = row.get(key)
            return None if pd.isna(item) else str(item)
        records.append({"date":str(date.date()) if pd.notna(date) else None,
                        "product_id":value("product_id"), "transaction_id":value("transaction_id"),
                        "status":value("transaction_status"), "type":value("transaction_type"),
                        "quantity":float(quantity) if pd.notna(quantity) and math.isfinite(quantity) else None,
                        "reason":"Cancelled or returned status" if excluded.loc[index] else "Negative quantity"})
    return records

def product_quality(frame):
    end = frame.date.max()
    products = []
    for product, group in frame.groupby("product_id"):
        daily = group.groupby("date").demand.sum()
        days = (end - daily.index.min()).days + 1
        q1, q3 = daily.quantile([.25,.75])
        products.append({"product_id":product, "start":str(daily.index.min().date()),
                         "end":str(daily.index.max().date()), "calendar_days":days,
                         "observed_days":len(daily), "missing_days":days-len(daily),
                         "zero_days":int((daily == 0).sum()),
                         "positive_days":int((daily > 0).sum()),
                         "observed_frequency":len(daily)/days,
                         "mean":float(daily.mean()), "median":float(daily.median()),
                         "maximum":float(daily.max()),
                         "large_days":int((daily > q3 + 1.5*(q3-q1)).sum()),
                         "preliminary_eligible":days >= 28 and len(daily) >= 20})
    return products
