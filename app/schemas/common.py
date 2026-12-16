"""Shared Pydantic schemas for pagination and error responses."""

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    """Generic paginated collection wrapper."""

    items: list[T]
    total: int = Field(..., ge=0, description="Total matching records.")
    limit: int = Field(..., ge=1, description="Maximum items per page.")
    offset: int = Field(..., ge=0, description="Number of skipped items.")


class ErrorDetail(BaseModel):
    """Structured error payload."""

    code: str
    message: str
    details: Any = None


class ErrorResponse(BaseModel):
    """Standard API error envelope."""

    error: ErrorDetail
