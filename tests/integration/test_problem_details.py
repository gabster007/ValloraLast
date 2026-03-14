from fastapi.testclient import TestClient

from apps.api.app.main import app


client = TestClient(app)


def _assert_problem_shape(payload: dict) -> None:
    for field in ('type', 'title', 'status', 'detail', 'instance', 'trace_id'):
        assert field in payload


def test_unauthorized_response_is_problem_details() -> None:
    response = client.get('/api/v1/company/PETR4')
    assert response.status_code == 401
    assert response.headers['content-type'].startswith('application/problem+json')
    _assert_problem_shape(response.json())


def test_not_found_response_is_problem_details() -> None:
    response = client.get('/api/v1/does-not-exist')
    assert response.status_code == 404
    assert response.headers['content-type'].startswith('application/problem+json')
    _assert_problem_shape(response.json())
