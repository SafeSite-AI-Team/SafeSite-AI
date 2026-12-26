"""Shared Pydantic schemas for pagination and generic API responses."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class MessageResponse(BaseModel):
    """Simple confirmation message response."""

    message: str


class PaginatedResponse(BaseModel, Generic[T]):
    """Standard paginated collection response envelope."""

    items: list[T]
    total: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    page_size: int = Field(..., ge=1)
    pages: int = Field(..., ge=0)
