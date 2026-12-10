"""Read routes of the certified schedule's tables (P2-SCH2). A stub in S2 so the hook names a
module that loads; the routes arrive with their own pieces."""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(tags=["schedule"])
