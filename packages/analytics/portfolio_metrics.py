import math


def annualized_return(total_return: float, trading_days: int) -> float:
    if trading_days <= 0:
        return 0.0
    return ((1 + total_return) ** (252 / trading_days)) - 1


def volatility(daily_returns: list[float]) -> float:
    if len(daily_returns) < 2:
        return 0.0
    mean = sum(daily_returns) / len(daily_returns)
    variance = sum((x - mean) ** 2 for x in daily_returns) / (len(daily_returns) - 1)
    return math.sqrt(variance) * math.sqrt(252)


def sharpe_ratio(daily_returns: list[float], daily_risk_free: float) -> float:
    vol = volatility(daily_returns)
    if vol == 0:
        return 0.0
    excess = [r - daily_risk_free for r in daily_returns]
    avg = sum(excess) / len(excess)
    return (avg * 252) / vol
