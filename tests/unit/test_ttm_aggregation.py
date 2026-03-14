from types import SimpleNamespace

from apps.api.app.api.v1.analysis import _aggregate_statement_rows


def test_aggregate_statement_rows_sums_by_line_code():
    q1 = [SimpleNamespace(line_code='3.01', line_name='Receita', value=100), SimpleNamespace(line_code='3.05', line_name='EBIT', value=20)]
    q2 = [SimpleNamespace(line_code='301', line_name='Receita', value=110), SimpleNamespace(line_code='305', line_name='EBIT', value=22)]

    aggregated = _aggregate_statement_rows([q1, q2])
    values = {str(x.line_code).replace('.', ''): float(x.value) for x in aggregated}

    assert values['301'] == 210.0
    assert values['305'] == 42.0
