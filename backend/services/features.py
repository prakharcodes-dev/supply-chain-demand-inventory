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

def seasonal_features(x):
    x = np.asarray(x, dtype=float)
    day = 2 * np.pi * x[:, 4] / 7
    month = 2 * np.pi * (x[:, 5] - 1) / 12
    return np.column_stack([x[:, :4], x[:, 2] - x[:, 3],
                            np.sin(day), np.cos(day), np.sin(month), np.cos(month)])

