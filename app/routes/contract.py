"""Shared pieces of the official agent-search/1 contract."""
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.utils.url_safety import UnsafeURLError


class ContractRequest(BaseModel):
    contract: Literal["agent-search/1"]
    url: str


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


def install_error_handlers(app: FastAPI) -> None:
    """M4: call this on the real app."""
    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        return _error(exc.status, exc.code, exc.message)

    @app.exception_handler(UnsafeURLError)
    async def unsafe(request: Request, exc: UnsafeURLError):
        return _error(400, "blocked", "URL is not allowed.")

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        return _error(400, "unsupported", "Missing or invalid request fields.")
