import numpy as np
import pandas as pd
from backend.services.models import LinearRegression, RandomForestRegressor
from backend.services.features import features, supervised

def metrics(actual, predicted):
    a, p = np.asarray(actual), np.asarray(predicted)
    err = np.abs(a-p)
    nonzero = a != 0
    return {"mae": float(err.mean()), "rmse": float(np.sqrt(np.mean((a-p)**2))),
            "mape": float(np.mean(err[nonzero]/np.abs(a[nonzero]))*100) if nonzero.any() else None,
            "wape": float(err.sum()/np.abs(a).sum()*100) if np.abs(a).sum() else None}

def daily_series(frame, end=None):
    series = frame.groupby("date").demand.sum().sort_index()
    return series.reindex(pd.date_range(series.index[0], end or series.index[-1])).astype(float)

def fit_model(model, history):
    if model is None:
        return
    # Forward fill only past observations for feature construction. Missing
    # targets are excluded from fitting and scoring.
    filled = history.ffill()
    x,y = supervised(filled)
    observed = history.iloc[14:].notna().to_numpy()
    if not observed.any():
        raise ValueError("Insufficient observed training targets.")
    model.fit(x[observed], y[observed])

def predict(name, model, history, dates):
    values = history.ffill().to_list()
    out = []
    for date in dates:
        if name == "naive":
            value = values[-1]
        elif name == "moving_average":
            value = float(np.mean(values[-7:]))
        else:
            value = float(model.predict([features(values, date)])[0])
        value = max(0., value)
        out.append(value)
        values.append(value)
    return out

def score(name, model, history, window):
    observed = window.notna().to_numpy()
    if not observed.any():
        raise ValueError("Validation and test periods need observed demand.")
    predicted = np.asarray(predict(name, model, history, window.index))
    return metrics(window.to_numpy()[observed], predicted[observed])

def run_product(frame, horizon, end=None):
    series = daily_series(frame, end)
    if len(series) < 28 or series.notna().sum() < 20:
        raise ValueError("At least 28 calendar days and 20 observations are required.")
    train_end = max(15, int(len(series)*.6))
    val_end = max(train_end+1, int(len(series)*.8))
    train, val, test = series.iloc[:train_end], series.iloc[train_end:val_end], series.iloc[val_end:]
    models = {"naive": None, "moving_average": None, "linear": LinearRegression(),
              "random_forest": RandomForestRegressor(n_estimators=40, min_samples_leaf=2, random_state=42)}
    validation = {}
    for name, model in models.items():
        fit_model(model, train)
        validation[name] = score(name, model, train, val)
    best = min(validation, key=lambda n: validation[n]["mae"])
    scores = {}
    for name, model in models.items():
        fit_model(model, series.iloc[:val_end])
        scores[name] = score(name, model, series.iloc[:val_end], test)
    model = models[best]
    fit_model(model, series)
    dates = pd.date_range(series.index[-1]+pd.Timedelta(days=1), periods=horizon)
    predictions = predict(best, model, series, dates)
    return {"best": best, "metrics": scores, "validation_metrics": validation,
            "daily": [{"date": str(d.date()), "demand": v} for d,v in zip(dates,predictions)],
            "average": float(series.mean()), "std": float(series.std(ddof=1)),
            "total": float(sum(predictions)), "missing_days": int(series.isna().sum()),
            "split": {"train_days": len(train), "validation_days": len(val), "test_days": len(test)}}

def forecast(frame, horizon, end=None):
    results, skipped = {}, []
    if frame.empty:
        return {"products": results, "skipped": skipped, "horizon": horizon}
    end = end if end is not None else frame.date.max()
    for product, group in frame.groupby("product_id"):
        try:
            results[product] = run_product(group, horizon, end)
        except ValueError as exc:
            skipped.append({"product_id": product, "reason": str(exc)})
    return {"products": results, "skipped": skipped, "horizon": horizon}
