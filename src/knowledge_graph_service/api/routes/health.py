import os

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from knowledge_graph_service.config import settings
from knowledge_graph_service.services import graph as graph_service

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def liveness() -> dict:
    """Process is up. No dependency checks — used for restart decisions."""
    return {"status": "ok"}


@router.get("/ready")
def readiness() -> JSONResponse:
    """Process can serve traffic — checks the static graph actually
    loaded (non-empty) and that the incidents file's directory is
    writable, since a write failing silently there is exactly the class
    of bug this project has already been bitten by once (see the S3
    persistence saga in vod-infra/README.md)."""
    checks = {
        "topology_loaded": graph_service.is_loaded(),
        "incidents_path_writable": os.access(os.path.dirname(settings.incidents_path) or ".", os.W_OK),
    }
    healthy = all(checks.values())
    return JSONResponse(
        status_code=200 if healthy else 503,
        content={"status": "ok" if healthy else "degraded", "checks": checks},
    )
