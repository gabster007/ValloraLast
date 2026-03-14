import numpy as np


def capm_cost_of_equity(risk_free: float, beta: float, market_return: float, country_risk: float = 0.0) -> float:
    return risk_free + beta * (market_return - risk_free) + country_risk


def cost_of_debt(interest_expense: float, total_debt: float) -> float:
    if total_debt <= 0:
        return 0.0
    return max(interest_expense / total_debt, 0.0)


def wacc(cost_of_equity: float, cost_of_debt: float, equity_value: float, debt_value: float, tax_rate: float) -> float:
    capital = equity_value + debt_value
    if capital <= 0:
        return 0.0
    return (equity_value / capital) * cost_of_equity + (debt_value / capital) * cost_of_debt * (1 - tax_rate)


def rolling_beta(asset_returns: np.ndarray, benchmark_returns: np.ndarray) -> float:
    if len(asset_returns) != len(benchmark_returns) or len(asset_returns) < 2:
        return 0.0
    cov = np.cov(asset_returns, benchmark_returns)
    denom = cov[1, 1]
    if denom == 0:
        return 0.0
    return float(cov[0, 1] / denom)
