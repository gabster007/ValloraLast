import hashlib
import json
from dataclasses import asdict
from dataclasses import dataclass


@dataclass(slots=True)
class DCFInputs:
    model_type: str  # fcff | fcfe
    current_cash_flow: float
    growth_rate: float
    terminal_growth: float
    discount_rate: float
    forecast_years: int
    net_debt: float = 0.0
    shares_outstanding: float = 1.0


def assumptions_hash(payload: dict) -> str:
    normalized = json.dumps(payload, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(normalized.encode('utf-8')).hexdigest()


def discounted_cash_flows(current_cash_flow: float, growth_rate: float, discount_rate: float, years: int) -> list[float]:
    flows: list[float] = []
    cf = current_cash_flow
    for year in range(1, years + 1):
        cf *= (1 + growth_rate)
        flows.append(cf / ((1 + discount_rate) ** year))
    return flows


def terminal_value(last_cash_flow: float, growth_rate: float, discount_rate: float, year: int) -> float:
    if discount_rate <= growth_rate:
        raise ValueError('Discount rate must be greater than terminal growth for Gordon Growth model')
    tv = (last_cash_flow * (1 + growth_rate)) / (discount_rate - growth_rate)
    return tv / ((1 + discount_rate) ** year)


def dcf_valuation(inputs: DCFInputs) -> dict:
    flows = discounted_cash_flows(
        current_cash_flow=inputs.current_cash_flow,
        growth_rate=inputs.growth_rate,
        discount_rate=inputs.discount_rate,
        years=inputs.forecast_years,
    )
    last_projected_cf = inputs.current_cash_flow * ((1 + inputs.growth_rate) ** inputs.forecast_years)
    tv = terminal_value(
        last_cash_flow=last_projected_cf,
        growth_rate=inputs.terminal_growth,
        discount_rate=inputs.discount_rate,
        year=inputs.forecast_years,
    )

    enterprise_value = sum(flows) + tv
    equity_value = enterprise_value - inputs.net_debt if inputs.model_type == 'fcff' else enterprise_value
    per_share_value = equity_value / max(inputs.shares_outstanding, 1e-9)

    return {
        'model_type': inputs.model_type,
        'forecast_flows_discounted': flows,
        'terminal_value_discounted': tv,
        'enterprise_value': enterprise_value,
        'equity_value': equity_value,
        'value_per_share': per_share_value,
    }


def run_scenarios(base: DCFInputs) -> dict:
    base_dict = asdict(base)
    scenarios = {
        'bear': DCFInputs(**{**base_dict, 'growth_rate': base.growth_rate - 0.01, 'discount_rate': base.discount_rate + 0.01}),
        'base': base,
        'bull': DCFInputs(**{**base_dict, 'growth_rate': base.growth_rate + 0.01, 'discount_rate': base.discount_rate - 0.01}),
    }
    return {name: dcf_valuation(inp) for name, inp in scenarios.items()}


def sensitivity_grid(base: DCFInputs, growth_steps: list[float], wacc_steps: list[float]) -> list[dict]:
    base_dict = asdict(base)
    grid = []
    for g in growth_steps:
        row = {'growth_rate': g, 'values': []}
        for w in wacc_steps:
            test = DCFInputs(**{**base_dict, 'growth_rate': g, 'discount_rate': w})
            row['values'].append({'wacc': w, 'value_per_share': dcf_valuation(test)['value_per_share']})
        grid.append(row)
    return grid
