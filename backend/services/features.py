import numpy as np
import pandas as pd

def features(values, date):
    return [values[-1], values[-7], float(np.mean(values[-7:])),
            float(np.mean(values[-14:])), date.day_of_week, date.month]

def supervised(series):
    x, y = [], []
    values = series.to_numpy(dtype=float).tolist()
    for i in range(14, len(values)):
        x.append(features(values[:i], series.index[i]))
        y.append(values[i])
    return np.asarray(x), np.asarray(y)

