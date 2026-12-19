"""Lightweight regression models for local daily series."""
import numpy as np

class ExponentialSmoothing:
    """Simple exponential smoothing with alpha selected on training errors."""
    def fit(self, history):
        values = history.to_numpy(dtype=float)
        best = float("inf")
        for alpha in np.linspace(.1,.9,9):
            level, errors = float(values[0]), []
            for value in values[1:]:
                if np.isfinite(value):
                    errors.append((value-level)**2)
                    level = alpha*value + (1-alpha)*level
            loss = float(np.mean(errors)) if errors else float("inf")
            if loss < best:
                best, self.alpha, self.level = loss, float(alpha), float(level)
        return self

class LinearRegression:
    def fit(self, x, y):
        self.coef = np.linalg.lstsq(np.column_stack([np.ones(len(x)), x]), y, rcond=None)[0]
        return self

    def predict(self, x):
        return np.column_stack([np.ones(len(x)), x]) @ self.coef

class RidgeRegression:
    def fit(self, x, y):
        x = np.asarray(x, dtype=float)
        self.center = x.mean(axis=0)
        self.scale = x.std(axis=0)
        self.scale[self.scale < 1e-10] = 1
        z = (x - self.center) / self.scale
        self.intercept = float(np.mean(y))
        self.coef = np.linalg.solve(z.T @ z + 10 * np.eye(z.shape[1]), z.T @ (y - self.intercept))
        return self

    def predict(self, x):
        return self.intercept + ((np.asarray(x) - self.center) / self.scale) @ self.coef

class CrostonSBA:
    def fit(self, history):
        size, interval, elapsed, previous = None, None, 0, False
        alpha = .1
        for value in history:
            if not np.isfinite(value):
                elapsed, previous = 0, False
                continue
            if value > 0:
                if size is None:
                    size = float(value)
                elif previous:
                    size += alpha * (value - size)
                    interval = float(elapsed + 1) if interval is None else interval + alpha * (elapsed + 1 - interval)
                elapsed, previous = 0, True
            elif previous:
                elapsed += 1
        self.level = (1 - alpha / 2) * size / interval if interval else 0.
        return self

class RandomForestRegressor:
    def __init__(self, n_estimators=40, min_samples_leaf=2, random_state=42, n_jobs=1):
        self.count = n_estimators
        self.leaf = min_samples_leaf
        self.seed = random_state

    def fit(self, x, y):
        rng = np.random.default_rng(self.seed)
        def grow(a, b, depth):
            mean = float(b.mean())
            if depth >= 7 or len(b) < 2*self.leaf or np.var(b) < 1e-10:
                return mean
            best, split = float("inf"), None
            for j in rng.choice(a.shape[1], size=max(1, int(np.sqrt(a.shape[1]))), replace=False):
                values = np.unique(a[:, j])
                if len(values) < 2:
                    continue
                thresholds = (values[:-1]+values[1:])/2
                if len(thresholds) > 16:
                    thresholds = thresholds[np.linspace(0,len(thresholds)-1,16).astype(int)]
                for t in thresholds:
                    left = a[:, j] <= t
                    if min(left.sum(), (~left).sum()) < self.leaf:
                        continue
                    loss = np.sum((b[left]-b[left].mean())**2) + np.sum((b[~left]-b[~left].mean())**2)
                    if loss < best:
                        best, split = loss, (j,t,left)
            if split is None:
                return mean
            j,t,left = split
            return (j,t,grow(a[left],b[left],depth+1),grow(a[~left],b[~left],depth+1))
        self.trees = []
        for _ in range(self.count):
            indices = rng.integers(0,len(y),len(y))
            self.trees.append(grow(x[indices],y[indices],0))
        return self

    def predict(self, x):
        def walk(tree, row):
            while isinstance(tree, tuple):
                j,t,left,right = tree
                tree = left if row[j] <= t else right
            return tree
        return np.asarray([np.mean([walk(t,row) for t in self.trees]) for row in x])
