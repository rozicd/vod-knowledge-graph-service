from datetime import datetime

from pydantic import BaseModel


class SparqlQueryRequest(BaseModel):
    query: str


class SparqlQueryResponse(BaseModel):
    # Each row: variable name -> string value (rdflib term, stringified —
    # see services/graph.py::_row_to_dict). Deliberately untyped/loose,
    # matching how agent-service's query_metrics tool hands the model raw
    # PromQL results rather than a rigid schema — the caller (eventually
    # the agent's query_knowledge_graph tool) wrote the query, so it knows
    # what shape to expect back.
    rows: list[dict[str, str | None]]


class IncidentCreateRequest(BaseModel):
    incident_id: str
    fault_type: str  # must match a vod:FaultType label seeded in topology.ttl, e.g. "Latency"
    caused_by: str  # must match a vod:Service local name, e.g. "catalog-service"
    symptoms: list[str] = []
    occurred_at: datetime
    similar_to: list[str] = []  # other incident_ids


class Incident(BaseModel):
    incident_id: str
    fault_type: str
    caused_by: str
    symptoms: list[str]
    occurred_at: datetime
    similar_to: list[str]


class TopologyEdge(BaseModel):
    service: str
    depends_on: str
    inferred: bool  # True if only reachable via transitive closure, not directly asserted


class TopologyResponse(BaseModel):
    services: list[str]
    edges: list[TopologyEdge]
