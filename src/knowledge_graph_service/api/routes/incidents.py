from fastapi import APIRouter, HTTPException, status

from knowledge_graph_service.schemas import Incident, IncidentCreateRequest
from knowledge_graph_service.services import graph as graph_service

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_incident(request: IncidentCreateRequest) -> dict:
    try:
        graph_service.add_incident(
            incident_id=request.incident_id,
            fault_type=request.fault_type,
            caused_by=request.caused_by,
            symptoms=request.symptoms,
            occurred_at=request.occurred_at,
            similar_to=request.similar_to,
        )
    except graph_service.GraphError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {"incident_id": request.incident_id, "status": "created"}


@router.delete("")
def reset_incidents() -> dict:
    """Remove ALL incidents (topology untouched). For the evaluation runner's
    per-trial history reset — not something the agent calls."""
    return {"deleted": graph_service.reset_incidents()}


@router.get("/{incident_id}", response_model=Incident)
def get_incident(incident_id: str) -> Incident:
    incident = graph_service.get_incident(incident_id)
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="incident not found")
    return incident
