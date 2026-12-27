"""Errors in the official contract shape."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas.models import ErrorDetail, ErrorResponse
from app.utils.url_safety import UnsafeURLError


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


def _error(status: int, code: str, message: str) -> JSONResponse:
    body = ErrorResponse(error=ErrorDetail(code=code, message=message[:300]))
    return JSONResponse(body.model_dump(), status_code=status)


def _http_error_code(status_code: int) -> str:
    if status_code == 404:
        return "not_found"
    if status_code in (401, 403):
        return "blocked"
    if status_code in (400, 405, 415, 422):
        return "unsupported"
    return "internal"


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        return _error(exc.status, exc.code, exc.message)

    @app.exception_handler(UnsafeURLError)
    async def unsafe(request: Request, exc: UnsafeURLError):
        return _error(400, "blocked", str(exc))

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        # Never echo the request: it may contain account credentials.
        return _error(400, "unsupported", "Missing or invalid request fields.")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        code = _http_error_code(exc.status_code)
        detail = exc.detail if isinstance(exc.detail, str) and exc.status_code < 500 else "Request failed."
        return _error(exc.status_code, code, detail)

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        # Never expose internal exception details or secrets.
        return _error(500, "internal", "Internal server error.")
