from packages.analytics.dcf import DCFInputs, dcf_valuation, run_scenarios, sensitivity_grid


def test_dcf_outputs_are_deterministic():
    inputs = DCFInputs(
        model_type='fcff',
        current_cash_flow=1000,
        growth_rate=0.05,
        terminal_growth=0.03,
        discount_rate=0.10,
        forecast_years=5,
        net_debt=200,
        shares_outstanding=100,
    )
    first = dcf_valuation(inputs)
    second = dcf_valuation(inputs)
    assert first == second
    assert first['value_per_share'] > 0


def test_scenarios_and_sensitivity_work_with_slots_dataclass():
    inputs = DCFInputs(
        model_type='fcff',
        current_cash_flow=1000,
        growth_rate=0.05,
        terminal_growth=0.03,
        discount_rate=0.10,
        forecast_years=5,
        net_debt=200,
        shares_outstanding=100,
    )
    scenarios = run_scenarios(inputs)
    grid = sensitivity_grid(inputs, growth_steps=[0.04, 0.05, 0.06], wacc_steps=[0.09, 0.10, 0.11])
    assert {'bear', 'base', 'bull'} <= set(scenarios.keys())
    assert len(grid) == 3
