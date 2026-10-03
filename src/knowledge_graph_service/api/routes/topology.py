from fastapi import APIRouter

from knowledge_graph_service.schemas import TopologyResponse
from knowledge_graph_service.services import graph as graph_service

router = APIRouter(prefix="/topology", tags=["topology"])


@router.get("", response_model=TopologyResponse)
def get_topology() -> TopologyResponse:
    services, edges = graph_service.get_topology()
    return TopologyResponse(services=services, edges=edges)
