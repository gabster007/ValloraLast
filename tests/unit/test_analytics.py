from packages.analytics.portfolio_metrics import annualized_return, sharpe_ratio


def test_annualized_return_positive():
    value = annualized_return(0.12, 252)
    assert value > 0


def test_sharpe_ratio_zero_volatility_is_zero():
    ratio = sharpe_ratio([0.01, 0.01, 0.01], 0.001)
    assert ratio == 0
