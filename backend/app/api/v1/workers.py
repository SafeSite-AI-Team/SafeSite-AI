"""Worker process health and import-isolation status endpoint."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.core.dependencies import require_supervisor_or_admin
from app.workers.manager import worker_manager

router = APIRouter(prefix="/workers", tags=["Workers & Runtime"])


@router.get(
    "/status",
    summary="Inspect isolated vision and embedding worker status",
    description=(
        "Reports live process status without spawning workers or importing "
        "PyTorch-backed packages inside the FastAPI process."
    ),
)
async def get_workers_status(
    _: dict[str, Any] = Depends(require_supervisor_or_admin),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    return worker_manager.full_status(settings)
