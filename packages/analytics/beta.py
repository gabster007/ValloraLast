import numpy as np


def beta(asset_returns: list[float], benchmark_returns: list[float]) -> float:
    if len(asset_returns) != len(benchmark_returns) or len(asset_returns) < 2:
        return 0.0
    a = np.array(asset_returns)
    b = np.array(benchmark_returns)
    cov = np.cov(a, b)
    if cov[1, 1] == 0:
        return 0.0
    return float(cov[0, 1] / cov[1, 1])
