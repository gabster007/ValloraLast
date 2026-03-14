from uuid import uuid4

from fastapi.exceptions import RequestValidationError
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class ProblemException(Exception):
    def __init__(self, status: int, title: str, detail: str, type_: str = 'about:blank'):
        self.status = status
        self.title = title
        self.detail = detail
        self.type_ = type_


def problem_response(
    request: Request,
    status: int,
    title: str,
    detail: str,
    type_: str = 'about:blank',
) -> JSONResponse:
    trace_id = str(uuid4())
    return JSONResponse(
        status_code=status,
        content={
            'type': type_,
            'title': title,
            'status': status,
            'detail': detail,
            'instance': str(request.url.path),
            'trace_id': trace_id,
        },
        media_type='application/problem+json',
    )


async def problem_exception_handler(request: Request, exc: ProblemException) -> JSONResponse:
    return problem_response(request, exc.status, exc.title, exc.detail, exc.type_)


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return problem_response(
        request,
        status=exc.status_code,
        title='HTTP Error',
        detail=str(exc.detail),
        type_=f'https://docs.vallora.dev/errors/http-{exc.status_code}',
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return problem_response(
        request,
        status=422,
        title='Validation Error',
        detail=str(exc),
        type_='https://docs.vallora.dev/errors/validation',
    )


async def unhandled_exception_handler(request: Request, _: Exception) -> JSONResponse:
    return problem_response(
        request,
        status=500,
        title='Internal Server Error',
        detail='Unexpected server error',
        type_='https://docs.vallora.dev/errors/internal',
    )
