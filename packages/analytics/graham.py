def graham_intrinsic_value(eps: float, growth_rate_percent: float, aaa_yield_percent: float = 4.4) -> float:
    if aaa_yield_percent <= 0:
        raise ValueError('aaa_yield_percent must be > 0')
    return eps * (8.5 + 2 * growth_rate_percent) * 4.4 / aaa_yield_percent
