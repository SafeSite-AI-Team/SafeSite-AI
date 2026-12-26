"""Pagination helper shared by domain services."""

from __future__ import annotations

import math
from typing import Any

from app.schemas.common import PaginatedResponse


def build_paginated_response(
    *,
    items: list[Any],
    total: int,
    page: int,
    page_size: int,
) -> PaginatedResponse[Any]:
    """Compute page count and wrap serialized records in ``PaginatedResponse``."""
    pages = math.ceil(total / page_size) if total > 0 else 0
    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )
