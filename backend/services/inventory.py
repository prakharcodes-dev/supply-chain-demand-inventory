"""Transparent inventory planning rules. Risk categories are not probabilities."""
import math
from statistics import NormalDist

def recommend(product, forecast, stock, lead, service, ordering_cost, holding_cost,
              incoming=None, backorders=None, available=None, lead_std=0, unit_cost=None):
    if lead <= 0 or ordering_cost <= 0 or holding_cost <= 0 or not .5 < service < 1:
        raise ValueError("Lead time, costs and service level must be valid.")
    if any(v is not None and v < 0 for v in (stock,incoming,backorders,available,lead_std,unit_cost)):
        raise ValueError("Inventory inputs cannot be negative.")
    average = forecast["average"]
    daily = [row["demand"] for row in forecast["daily"]]
    rate = sum(daily)/len(daily) if daily else average
    whole = min(int(lead), len(daily))
    lead_demand = sum(daily[:whole]) + max(0,lead-whole)*rate
    if lead < len(daily) and lead != int(lead):
        lead_demand = sum(daily[:int(lead)]) + (lead-int(lead))*daily[int(lead)]
    # Independent demand and lead time, with lead measured in days.
    observed = forecast.get("observed_days")
    calendar = forecast.get("calendar_days")
    sufficient = observed is None or (observed >= 30 and observed / calendar >= .5)
    safety = (NormalDist().inv_cdf(service) * math.sqrt(lead*forecast["std"]**2 + rate**2*lead_std**2)
              if sufficient else None)
    rop = lead_demand + safety if safety is not None else None
    eoq = math.sqrt(2 * rate * 365 * ordering_cost / holding_cost) if rate else 0
    position = stock+incoming-backorders if all(v is not None for v in (stock,incoming,backorders)) else None
    planning = position if position is not None else stock
    basis = ("Inventory position" if position is not None else
             "Stock unknown" if stock is None else "On-hand proxy; incoming or backorders unknown")
    quantity = 0
    if planning is None or rop is None:
        action, risk, quantity = "Insufficient information", "Unknown", None
    else:
        risk = ("Critical" if planning <= 0 and lead_demand > 0 else
                "High" if planning < lead_demand else "Medium" if planning <= rop else "Low")
        if rate > 0 and planning <= rop:
            action, quantity = "Reorder now", math.ceil(max(eoq, rop-planning))
        elif planning > rop+eoq and planning > forecast["total"]:
            action = "Reduce excess inventory"
        elif rate > 0 and planning <= rop+rate*3:
            action, quantity = "Reorder soon", math.ceil(eoq)
        else:
            action = "Monitor demand" if rate == 0 else "Maintain current stock"
    exposure = max(0, lead_demand-planning) if planning is not None else None
    explanation = ("At or below zero with expected demand" if risk == "Critical" else
                   "Below expected lead-time demand" if risk == "High" else
                   "At or below the reorder point" if risk == "Medium" else
                   "Above the reorder point" if risk == "Low" else
                   "Stock is unknown" if planning is None else "Insufficient observed demand for safety stock")
    warning = ("Stock is unusually large relative to the forecast; verify units and snapshot."
               if stock is not None and stock > max(100, 10 * max(forecast["total"], lead_demand, 1)) else None)
    return {"product_id":product,"stock":stock,"available_inventory":available,
            "incoming_orders":incoming,"backorders":backorders,"inventory_position":position,
            "planning_basis":basis,"forecast":forecast["total"],"average_daily":average,
            "lead_days":lead,"lead_time_std":lead_std,"lead_demand":lead_demand,
            "safety_stock":safety,"reorder_point":rop,"eoq":eoq,"quantity":quantity,"risk":risk,
            "action":action,"stockout_exposure":exposure,
            "coverage_days":max(0,planning)/rate if planning is not None and rate else None,
            "inventory_value":stock*unit_cost if stock is not None and unit_cost is not None else None,
            "risk_explanation":explanation,"inventory_warning":warning,
            "reason":f"{basis}. Lead-time demand {lead_demand:.1f}; " +
                     (f"reorder point {rop:.1f}." if rop is not None else "reorder point unavailable.")}
