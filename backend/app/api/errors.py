"""Turns exceptions into the error format of docs/05-api-spec.md section 1."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.domain.errors import (
    DomainError,
    Forbidden,
    InvalidState,
    NotFound,
    Unauthenticated,
    ValidationFailed,
    VersionConflict,
)

logger = logging.getLogger(__name__)

_DOMAIN_ERRORS: dict[type[DomainError], tuple[int, str]] = {
    ValidationFailed: (400, "VALIDATION_ERROR"),
    Unauthenticated: (401, "UNAUTHENTICATED"),
    Forbidden: (403, "FORBIDDEN"),
    NotFound: (404, "NOT_FOUND"),
    InvalidState: (409, "INVALID_STATE"),
    VersionConflict: (409, "CONFLICT"),
}
_HTTP_CODES = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}


def _body(status: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail, "code": code}, status_code=status)


def add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    def domain_error(request: Request, exc: DomainError) -> JSONResponse:
        known = _DOMAIN_ERRORS.get(type(exc))
        if known is None:
            return unexpected(request, exc)
        return _body(*known, str(exc))

    @app.exception_handler(RequestValidationError)
    def invalid_input(request: Request, exc: RequestValidationError) -> JSONResponse:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in e['loc'][1:]) or 'body'}: {e['msg']}"
            for e in exc.errors()
        )
        return _body(400, "VALIDATION_ERROR", problems)

    @app.exception_handler(HTTPException)
    def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        return _body(exc.status_code, _HTTP_CODES.get(exc.status_code, "HTTP_ERROR"), exc.detail)

    @app.exception_handler(Exception)
    def unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unexpected error path=%s", request.url.path, exc_info=exc)
        return _body(500, "INTERNAL", "Something went wrong. The details are in the server log.")
