def current_ratio(current_assets: float, current_liabilities: float) -> float | None:
    if current_liabilities == 0:
        return None
    return current_assets / current_liabilities


def debt_to_equity(total_debt: float, equity: float) -> float | None:
    if equity == 0:
        return None
    return total_debt / equity


def roe(net_income: float, equity: float) -> float | None:
    if equity == 0:
        return None
    return net_income / equity


def ebit_margin(ebit: float, revenue: float) -> float | None:
    if revenue == 0:
        return None
    return ebit / revenue
