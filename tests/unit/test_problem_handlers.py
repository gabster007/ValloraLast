from fastapi.exceptions import RequestValidationError
from starlette.requests import Request

from apps.api.app.core.problem import validation_exception_handler


def _request(path: str = '/api/v1/test') -> Request:
    scope = {
        'type': 'http',
        'http_version': '1.1',
        'method': 'GET',
        'scheme': 'http',
        'path': path,
        'raw_path': path.encode(),
        'query_string': b'',
        'headers': [],
        'client': ('testclient', 50000),
        'server': ('testserver', 80),
        'root_path': '',
    }
    return Request(scope)


async def test_validation_exception_handler_returns_problem_details() -> None:
    exc = RequestValidationError([{'loc': ('path', 'fiscal_year'), 'msg': 'Input should be a valid integer', 'type': 'int_parsing'}])
    response = await validation_exception_handler(_request('/api/v1/analysis/PETR4/ratios/not-a-year'), exc)
    payload = response.body.decode()

    assert response.status_code == 422
    assert response.media_type == 'application/problem+json'
    assert '"type":"https://docs.vallora.dev/errors/validation"' in payload
    assert '"status":422' in payload
