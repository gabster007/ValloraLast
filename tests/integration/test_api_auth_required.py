from fastapi.testclient import TestClient

from apps.api.app.main import app


client = TestClient(app)


def test_protected_endpoints_require_bearer_token() -> None:
    cases = [
        ('GET', '/api/v1/portfolio/wallets', None),
        ('POST', '/api/v1/portfolio/wallets', {'name': 'Main', 'base_currency': 'BRL'}),
        ('GET', '/api/v1/company/PETR4', None),
        ('GET', '/api/v1/financials/PETR4/BPA/2024', None),
        ('POST', '/api/v1/valuation/PETR4/dcf', {}),
        ('GET', '/api/v1/analysis/PETR4/ratios/2024', None),
        ('GET', '/api/v1/prices/PETR4/1y', None),
    ]

    for method, path, payload in cases:
        if method == 'GET':
            response = client.get(path)
        else:
            response = client.post(path, json=payload)
        assert response.status_code == 401, f'{method} {path} must require auth'
