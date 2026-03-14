def ddm_intrinsic_value(dividend_per_share: float, growth_rate: float, required_return: float) -> float | None:
    if dividend_per_share <= 0:
        return None
    if required_return <= growth_rate:
        return None
    return (dividend_per_share * (1 + growth_rate)) / (required_return - growth_rate)
