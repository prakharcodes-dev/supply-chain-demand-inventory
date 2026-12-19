import numpy as np
import pandas as pd
from datetime import datetime, timezone
from backend.services.models import LinearRegression, RandomForestRegressor, ExponentialSmoothing, RidgeRegression, CrostonSBA
from backend.services.features import features, supervised, seasonal_features

class InsufficientHistory(ValueError):
    pass

def metrics(actual, predicted):
    a, p = np.asarray(actual), np.asarray(predicted)
    err = np.abs(a-p)
    nonzero = a != 0
    return {"mae": float(err.mean()), "rmse": float(np.sqrt(np.mean((a-p)**2))),
            "bias": float(np.mean(p-a)), "observations": int(a.size),
            "mape": float(np.mean(err[nonzero]/np.abs(a[nonzero]))*100) if nonzero.any() else None,
            "wape": float(err.sum()/np.abs(a).sum()*100) if np.abs(a).sum() else None}

def daily_series(frame, end=None):
    series = frame.groupby("date").demand.sum().sort_index()
    return series.reindex(pd.date_range(series.index[0], end or series.index[-1])).astype(float)

def fit_model(model, history):
    if model is None:
        return
    if isinstance(model, (ExponentialSmoothing, CrostonSBA)):
        model.fit(history)
        return
    # Forward fill only past observations for feature construction. Missing
    # targets are excluded from fitting and scoring.
    filled = history.ffill()
    x,y = supervised(filled)
    observed = history.iloc[14:].notna().to_numpy()
    if not observed.any():
        raise InsufficientHistory("More observed days are needed after the 14-day feature window.")
    model.fit(seasonal_features(x[observed]) if isinstance(model, RidgeRegression) else x[observed], y[observed])

def predict(name, model, history, dates):
    values = history.ffill().to_list()
    out = []
    for date in dates:
        if name == "naive":
            value = values[-1]
        elif name == "seasonal_naive":
            value = values[-7]
        elif name in {"exponential_smoothing", "croston_sba"}:
            value = model.level
        elif name == "moving_average":
            value = float(np.mean(values[-7:]))
        elif name == "ridge":
            value = float(model.predict(seasonal_features([features(values, date)]))[0])
        else:
            value = float(model.predict([features(values, date)])[0])
        value = max(0., value)
        out.append(value)
        values.append(value)
    return out

def score(name, model, history, window):
    observed = window.notna().to_numpy()
    if not observed.any():
        raise InsufficientHistory("Validation and test periods need observed demand.")
    predicted = np.asarray(predict(name, model, history, window.index))
    return metrics(window.to_numpy()[observed], predicted[observed])

def backtest(series, validation_end, models):
    """Expanding origins within the development period; test data stays untouched."""
    first = max(21, int(validation_end * .6))
    width = max(1, min(14, (validation_end-first)//3))
    origins = list(range(max(first, validation_end-3*width), validation_end, width))
    folds = []
    for origin in origins:
        history = series.iloc[:origin]
        window = series.iloc[origin:min(origin+width, validation_end)]
        if history.iloc[14:].notna().any() and window.notna().any():
            folds.append((history, window))
    if not folds:
        raise InsufficientHistory("More observed days are needed for expanding-window validation.")
    actual = []
    predictions = {name: [] for name in models}
    for history, window in folds:
        mask = window.notna().to_numpy()
        actual.extend(window.to_numpy()[mask])
        for name, model in models.items():
            fit_model(model, history)
            predictions[name].extend(np.asarray(predict(name, model, history, window.index))[mask])
    windows = [{"train_end":str(h.index[-1].date()), "start":str(w.index[0].date()),
                "end":str(w.index[-1].date()), "observations":int(w.notna().sum())} for h,w in folds]
    return {name: metrics(actual, values) for name, values in predictions.items()}, windows

def run_product(frame, horizon, end=None):
    series = daily_series(frame, end)
    if len(series) < 28 or series.notna().sum() < 20:
        raise InsufficientHistory("At least 28 calendar days and 20 observed days are required.")
    val_end = max(16, int(len(series)*.8))
    test = series.iloc[val_end:]
    models = {"naive": None, "seasonal_naive": None, "moving_average": None,
              "exponential_smoothing": ExponentialSmoothing(), "linear": LinearRegression(),
              "random_forest": RandomForestRegressor(n_estimators=40, min_samples_leaf=2, random_state=42),
              "ridge": RidgeRegression()}
    initial = series.iloc[:max(21, int(val_end * .6))]
    if initial.notna().all() and (initial == 0).any() and (initial > 0).sum() >= 2:
        models["croston_sba"] = CrostonSBA()
    validation, windows = backtest(series, val_end, models)
    best = min(validation, key=lambda n: validation[n]["mae"])
    scores, holdout = {}, []
    predictions = {}
    for name, model in models.items():
        fit_model(model, series.iloc[:val_end])
        predictions[name] = predict(name, model, series.iloc[:val_end], test.index)
        mask = test.notna().to_numpy()
        if not mask.any():
            raise InsufficientHistory("The holdout needs observed demand.")
        scores[name] = metrics(test.to_numpy()[mask], np.asarray(predictions[name])[mask])
    for offset, (date, actual) in enumerate(test.items()):
        if pd.notna(actual):
            holdout.append({"date":str(date.date()), "offset":offset, "actual":float(actual),
                            "predictions":{name:float(values[offset]) for name,values in predictions.items()}})
    model = models[best]
    fit_model(model, series)
    dates = pd.date_range(series.index[-1]+pd.Timedelta(days=1), periods=horizon)
    predictions = predict(best, model, series, dates)
    stamp = datetime.now(timezone.utc).isoformat()
    artifact = {"algorithm": best, "state": dump_model(model), "history": series.ffill().tail(14).tolist(),
                "last_date": str(series.index[-1].date())}
    result = {"best": best, "metrics": scores, "validation_metrics": validation, "backtest_folds": len(windows),
            "backtest_windows": windows,
            "generated_at": stamp, "training_start": str(series.index[0].date()),
            "training_end": str(series.index[-1].date()),
            "history": [{"date":str(d.date()),"demand":None if pd.isna(v) else float(v)} for d,v in series.tail(180).items()],
            "actual_vs_predicted": [{"date":r["date"],"actual":r["actual"],"predicted":r["predictions"][best]} for r in holdout],
            "holdout_predictions": holdout,
            "_artifact": artifact,
            "daily": [{"date": str(d.date()), "demand": v} for d,v in zip(dates,predictions)],
            "average": float(series.mean()), "std": float(series.std(ddof=1)),
            "total": float(sum(predictions)), "missing_days": int(series.isna().sum()),
            "observed_days": int(series.notna().sum()), "calendar_days": len(series),
            "split": {"train_days": (pd.Timestamp(windows[0]["start"])-series.index[0]).days,
                "validation_days": sum((pd.Timestamp(w["end"])-pd.Timestamp(w["start"])).days+1 for w in windows),
                "test_days": len(test)}}
    return for_horizon(result, horizon)

def for_horizon(result, horizon):
    rows = [r for r in result["holdout_predictions"] if r["offset"] < horizon]
    names = result["metrics"]
    scores = {name:metrics([r["actual"] for r in rows], [r["predictions"][name] for r in rows])
              for name in names} if rows else {}
    return {**result, "horizon_metrics":scores, "evaluation_horizon":horizon}

def summarize(products):
    rows = [(p["best"], r) for p in products.values() for r in p["holdout_predictions"]
            if r["offset"] < p["evaluation_horizon"]]
    names = sorted({name for p in products.values() for name in p["horizon_metrics"]})
    def combined(pairs):
        return metrics([a for a,p in pairs], [p for a,p in pairs]) if pairs else None
    return {"selected":combined([(r["actual"],r["predictions"][best]) for best,r in rows]),
            "models":{name:combined([(r["actual"],r["predictions"][name]) for _,r in rows
                                     if name in r["predictions"]]) for name in names}}

def dump_model(model):
    if model is None:
        return None
    if isinstance(model, LinearRegression):
        return {"coefficients": model.coef.tolist()}
    if isinstance(model, ExponentialSmoothing):
        return {"alpha":model.alpha,"level":model.level}
    if isinstance(model, CrostonSBA):
        return {"level":model.level}
    if isinstance(model, RidgeRegression):
        return {"center":model.center.tolist(),"scale":model.scale.tolist(),
                "intercept":model.intercept,"coef":model.coef.tolist()}
    def tree(node):
        if not isinstance(node, tuple):
            return float(node)
        j,t,left,right = node
        return [int(j),float(t),tree(left),tree(right)]
    return {"trees": [tree(t) for t in model.trees]}

def load_model(algorithm, state):
    if algorithm in {"naive", "seasonal_naive", "moving_average"}:
        return None
    if algorithm == "linear":
        model = LinearRegression()
        model.coef = np.asarray(state["coefficients"], dtype=float)
        return model
    if algorithm == "exponential_smoothing":
        model = ExponentialSmoothing()
        model.alpha, model.level = state["alpha"], state["level"]
        return model
    if algorithm == "croston_sba":
        model = CrostonSBA()
        model.level = state["level"]
        return model
    if algorithm == "ridge":
        model = RidgeRegression()
        model.center, model.scale = np.asarray(state["center"]), np.asarray(state["scale"])
        model.intercept, model.coef = state["intercept"], np.asarray(state["coef"])
        return model
    if algorithm == "random_forest":
        def tree(node):
            return (int(node[0]), float(node[1]), tree(node[2]), tree(node[3])) if isinstance(node,list) else float(node)
        model = RandomForestRegressor()
        model.trees = [tree(t) for t in state["trees"]]
        return model
    raise ValueError("Unknown model algorithm.")

def infer(artifact, horizon):
    model = load_model(artifact["algorithm"], artifact["state"])
    last = pd.Timestamp(artifact["last_date"])
    dates = pd.date_range(last+pd.Timedelta(days=1), periods=horizon)
    history = pd.Series(artifact["history"])
    values = predict(artifact["algorithm"], model, history, dates)
    return [{"date":str(d.date()),"demand":v} for d,v in zip(dates,values)]

def forecast(frame, horizon, end=None):
    results, skipped = {}, []
    if frame.empty:
        return {"products": results, "skipped": skipped, "horizon": horizon}
    end = end if end is not None else frame.date.max()
    for product, group in frame.groupby("product_id"):
        try:
            results[product] = run_product(group, horizon, end)
        except InsufficientHistory as exc:
            skipped.append({"product_id": product, "reason": str(exc),
                            "start": str(group.date.min().date()), "end": str(group.date.max().date()),
                            "observed_days": int(group.date.nunique())})
    return {"products": results, "skipped": skipped, "horizon": horizon}
