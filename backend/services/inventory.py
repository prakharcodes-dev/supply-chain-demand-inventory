import math
from statistics import NormalDist

def recommend(product, forecast, stock, lead, service, ordering_cost, holding_cost):
    average = forecast["average"]
    safety = NormalDist().inv_cdf(service) * forecast["std"] * math.sqrt(lead)
    daily = [row["demand"] for row in forecast["daily"]]
    forecast_rate = sum(daily) / len(daily) if daily else average
    lead_demand = forecast_rate * lead
    rop = lead_demand + safety
    annual = forecast_rate * 365
    eoq = math.sqrt(2 * annual * ordering_cost / holding_cost) if annual else 0
    projected = forecast_rate * lead
    quantity = 0
    if stock <= rop and average > 0:
        quantity = math.ceil(max(eoq, rop-stock))
        action = "Reorder now"
    elif stock > rop + eoq and stock > forecast["total"]:
        action = "Reduce excess inventory"
    elif average > 0 and stock <= rop + average * 3:
        action = "Reorder soon"
    elif average == 0:
        action = "Monitor demand"
    else:
        action = "Maintain current stock"
    risk = "High" if stock < projected else "Elevated" if stock <= rop else "Low"
    return {"product_id": product, "stock": stock, "forecast": forecast["total"],
            "average_daily": average, "lead_demand": lead_demand, "safety_stock": safety,
            "reorder_point": rop, "eoq": eoq, "quantity": quantity, "risk": risk,
            "action": action, "reason": f"Stock {stock:g}; lead-time demand {lead_demand:.1f}; reorder point {rop:.1f}."}

