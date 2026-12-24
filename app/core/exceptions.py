"""Domain exceptions and consistent JSON error handlers."""

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError


logger = logging.getLogger("app.errors")


class AppError(Exception):
    """Base application exception mapped to a structured HTTP JSON response."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        code: str = "application_error",
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details


class NotFoundError(AppError):
    """Raised when a requested entity does not exist."""

    def __init__(self, message: str, details: Any = None) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_404_NOT_FOUND,
            code="not_found",
            details=details,
        )


class ConflictError(AppError):
    """Raised on uniqueness or state-transition conflicts."""

    def __init__(self, message: str, details: Any = None) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_409_CONFLICT,
            code="conflict",
            details=details,
        )


class ValidationDomainError(AppError):
    """Raised when business rules or input invariants are violated."""

    def __init__(self, message: str, details: Any = None) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_400_BAD_REQUEST,
            code="validation_error",
            details=details,
        )


class DatabaseOperationError(AppError):
    """Raised when a database connection or persistence failure occurs."""

    def __init__(self, message: str = "Database operation failed.", details: Any = None) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="database_error",
            details=details,
        )


class UnauthorizedError(AppError):
    """Raised when authentication credentials are missing, invalid, or expired."""

    def __init__(
        self,
        message: str = "Authentication credentials were not provided or are invalid.",
        details: Any = None,
    ) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="unauthorized",
            details=details,
        )


class ForbiddenError(AppError):
    """Raised when an authenticated user lacks the required role or permission."""

    def __init__(
        self,
        message: str = "You do not have permission to perform this action.",
        details: Any = None,
    ) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_403_FORBIDDEN,
            code="forbidden",
            details=details,
        )


def _error_payload(code: str, message: str, details: Any = None) -> dict[str, Any]:
    """Build a uniform error envelope."""
    payload: dict[str, Any] = {"error": {"code": code, "message": message}}
    if details is not None:
        payload["error"]["details"] = details
    return payload


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers on the FastAPI application."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=_error_payload(
                "request_validation_error",
                "Request validation failed.",
                # Only JSON-safe fields: "ctx" may hold exception objects and
                # "input" would echo submitted passwords back to the client.
                [{"type": e["type"], "loc": e["loc"], "msg": e["msg"]} for e in exc.errors()],
            ),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload("http_error", str(exc.detail)),
        )

    @app.exception_handler(IntegrityError)
    async def handle_integrity_error(_request: Request, _exc: IntegrityError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=_error_payload(
                "integrity_conflict",
                "Database integrity constraint violation.",
            ),
        )

    @app.exception_handler(OperationalError)
    async def handle_operational_error(
        _request: Request, _exc: OperationalError
    ) -> JSONResponse:
        logger.error("Database unavailable: %s", type(_exc.orig).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload(
                "database_unavailable",
                "Database connection error occurred.",
            ),
        )

    @app.exception_handler(SQLAlchemyError)
    async def handle_sqlalchemy_error(_request: Request, _exc: SQLAlchemyError) -> JSONResponse:
        # The statement and its parameters are not logged: they may contain password hashes.
        logger.error("Unexpected database error: %s", type(_exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload(
                "database_error",
                "An unexpected database error occurred.",
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
        logger.error("Unhandled exception", exc_info=_exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload(
                "internal_server_error",
                "An unexpected internal server error occurred.",
            ),
        )
