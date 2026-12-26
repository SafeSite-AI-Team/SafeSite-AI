"""Aggregated API v1 router.

Future phases will mount domain routers (auth, users, cameras, zones, rules,
videos, incidents, ai, rag, analytics, reports, notifications) here.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    ai,
    auth,
    cameras,
    documents,
    health,
    incidents,
    reports,
    safety_rules,
    users,
    videos,
    workers,
    zones,
)

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(users.router)
api_v1_router.include_router(cameras.router)
api_v1_router.include_router(zones.router)
api_v1_router.include_router(safety_rules.router)
api_v1_router.include_router(videos.router)
api_v1_router.include_router(workers.router)
api_v1_router.include_router(incidents.router)
api_v1_router.include_router(ai.router)
api_v1_router.include_router(documents.router)
api_v1_router.include_router(reports.router)
