"""Lightweight regression models for local daily series."""
import numpy as np

class LinearRegression:
    def fit(self, x, y):
        self.coef = np.linalg.lstsq(np.column_stack([np.ones(len(x)), x]), y, rcond=None)[0]
        return self

    def predict(self, x):
        return np.column_stack([np.ones(len(x)), x]) @ self.coef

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
