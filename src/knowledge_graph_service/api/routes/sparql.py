from fastapi import APIRouter, HTTPException, status

from knowledge_graph_service.schemas import SparqlQueryRequest, SparqlQueryResponse
from knowledge_graph_service.services import graph as graph_service

router = APIRouter(prefix="/sparql", tags=["sparql"])


@router.post("", response_model=SparqlQueryResponse)
def run_sparql_query(request: SparqlQueryRequest) -> SparqlQueryResponse:
    """The general-purpose power tool — this is what agent-service's
    (not yet built) `query_knowledge_graph` tool calls directly, handing
    the model's own raw SPARQL straight through, same pattern as
    agent-service's `query_metrics` tool handing raw PromQL to
    Prometheus rather than exposing a narrower fixed set of queries."""
    try:
        rows = graph_service.query(request.query)
    except graph_service.GraphError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return SparqlQueryResponse(rows=rows)
