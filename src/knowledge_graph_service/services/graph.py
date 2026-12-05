import logging
import os
import threading
from datetime import datetime

from opentelemetry import metrics
from rdflib import RDF, Graph, Literal, Namespace, URIRef

from knowledge_graph_service.config import settings
from knowledge_graph_service.schemas import Incident, TopologyEdge

logger = logging.getLogger(__name__)

VOD = Namespace("http://vod-platform.local/kg#")

_meter = metrics.get_meter(__name__)
_incidents_written_total = _meter.create_counter(
    "kg_incidents_written_total",
    unit="1",
    description="Number of incidents written to the knowledge graph",
)
_sparql_queries_total = _meter.create_counter(
    "kg_sparql_queries_total",
    unit="1",
    description="Number of SPARQL queries executed against the knowledge graph, by outcome",
)

# Three graphs, not one, to keep "what gets persisted" and "what gets
# queried" cleanly separate:
#   _static_graph    — topology.ttl, loaded once, never mutated.
#   _incidents_graph  — the actual persisted state (incidents.ttl); every
#                        write goes here, and only this graph is
#                        serialized back to disk.
#   _query_graph      — static + incidents, plus the hand-rolled
#                        transitive/symmetric closure (see
#                        _compute_closure) — rebuilt after every write.
#                        SPARQL queries run against this one.
# All access goes through _lock — rdflib's Graph isn't documented as
# thread-safe, and FastAPI can run sync route handlers concurrently across
# threadpool workers.
_lock = threading.Lock()
_static_graph = Graph()
_incidents_graph = Graph()
_query_graph = Graph()


class GraphError(Exception):
    """Bad SPARQL, or a write referenced something that doesn't exist."""


def load_graph() -> None:
    """Loads the static topology/ontology, then any existing persisted
    incidents, then computes the closure. Called once at startup
    (main.py) — not safe to call twice without losing in-memory state
    from a prior call, since it re-parses into the same module-level
    graphs rather than replacing them."""
    with _lock:
        _static_graph.parse(settings.topology_path, format="turtle")
        if os.path.exists(settings.incidents_path):
            _incidents_graph.parse(settings.incidents_path, format="turtle")
        else:
            logger.info("no existing %s yet — starting with zero incidents", settings.incidents_path)
        _rebuild_query_graph()


def _rebuild_query_graph() -> None:
    """Must be called with `_lock` already held."""
    global _query_graph
    combined = Graph()
    for triple in _static_graph:
        combined.add(triple)
    for triple in _incidents_graph:
        combined.add(triple)
    _compute_closure(combined)
    _query_graph = combined


def _compute_closure(graph: Graph) -> None:
    """Hand-rolled transitive closure of vod:dependsOn and symmetric
    closure of vod:similarTo — see topology.ttl's header comment for why
    this isn't a full OWL-RL reasoner (owlrl): empirically, full closure
    turned a 5-triple test graph into 122 triples of RDFS/OWL vocabulary
    boilerplate, which would pollute every SPARQL result and the
    persisted incidents file for no benefit at this ontology's size.
    Simple fixed-point loop — the ontology only has two property
    characteristics that need entailing, so this is both correct and
    trivially auditable, unlike a general reasoner's output."""
    changed = True
    while changed:
        changed = False
        for s, _p, o in list(graph.triples((None, VOD.dependsOn, None))):
            for _s2, _p2, o2 in list(graph.triples((o, VOD.dependsOn, None))):
                if (s, VOD.dependsOn, o2) not in graph and s != o2:
                    graph.add((s, VOD.dependsOn, o2))
                    changed = True
        for s, _p, o in list(graph.triples((None, VOD.similarTo, None))):
            if (o, VOD.similarTo, s) not in graph:
                graph.add((o, VOD.similarTo, s))
                changed = True


def query(sparql: str) -> list[dict[str, str | None]]:
    with _lock:
        try:
            result = _query_graph.query(sparql)
        except Exception as exc:
            # Deliberately broad: this is a trust boundary (arbitrary,
            # possibly LLM-generated SPARQL text) — malformed syntax
            # raises pyparsing.ParseException, not SPARQLError as might be
            # assumed (verified empirically while building this: a plain
            # `except SPARQLError` let a syntax error through uncaught as
            # a raw 500). rdflib/pyparsing don't document one common base
            # exception across every failure mode a bad query can hit, so
            # catching broadly here — and only here, at the boundary — is
            # the correct call rather than trying to enumerate every
            # possible exception type.
            _sparql_queries_total.add(1, {"status": "invalid_query"})
            raise GraphError(f"invalid SPARQL query: {exc}") from exc
        rows = [_row_to_dict(result.vars, row) for row in result]
    _sparql_queries_total.add(1, {"status": "ok"})
    return rows


def _row_to_dict(variables, row) -> dict[str, str | None]:
    return {str(var): (str(row[var]) if row[var] is not None else None) for var in variables}


def add_incident(
    *,
    incident_id: str,
    fault_type: str,
    caused_by: str,
    symptoms: list[str],
    occurred_at: datetime,
    similar_to: list[str] | None = None,
) -> None:
    """Writes one incident into `_incidents_graph`, persists that graph
    (only that one — never `_query_graph`, which also holds the
    static topology and inferred closure triples that don't belong in the
    dynamic file) to `settings.incidents_path`, then rebuilds the query
    graph so it's immediately visible to the next query. This is exactly
    the write path the thesis spec means by "svaki chaos-injected i
    realno detektovan incident se upisuje u graf" (§5.2) — chaos-injector
    and/or agent-service's own detection layer are the intended future
    callers, once either exists.
    """
    fault_type_uri = VOD[fault_type]
    caused_by_uri = VOD[caused_by]
    with _lock:
        if (fault_type_uri, RDF.type, VOD.FaultType) not in _static_graph:
            raise GraphError(f"unknown fault_type {fault_type!r} — not a seeded vod:FaultType")
        if (caused_by_uri, RDF.type, VOD.Service) not in _static_graph:
            raise GraphError(f"unknown caused_by {caused_by!r} — not a seeded vod:Service")

        incident_uri = VOD[f"incident-{incident_id}"]
        _incidents_graph.add((incident_uri, RDF.type, VOD.Incident))
        _incidents_graph.add((incident_uri, VOD.causedBy, caused_by_uri))
        _incidents_graph.add((incident_uri, VOD.hasFaultType, fault_type_uri))
        _incidents_graph.add((incident_uri, VOD.occurredAt, Literal(occurred_at.isoformat())))
        for symptom in symptoms:
            _incidents_graph.add((incident_uri, VOD.hasSymptom, Literal(symptom)))
        for other_id in similar_to or []:
            _incidents_graph.add((incident_uri, VOD.similarTo, VOD[f"incident-{other_id}"]))

        _incidents_graph.serialize(destination=settings.incidents_path, format="turtle")
        _rebuild_query_graph()
    _incidents_written_total.add(1, {"fault_type": fault_type})


def reset_incidents() -> int:
    """Deletes every incident (the dynamic data only — the static topology is
    untouched), persists the now-empty store, and rebuilds the query graph.
    Returns how many incidents were removed.

    Exists for the evaluation runner, which needs a known incident history
    before each trial (leave-one-out — see chaos-injector's evaluation
    package). Destructive by design: the incident store holds only
    chaos-injected incidents today, nothing that can't be regenerated.
    """
    with _lock:
        incident_uris = set(_incidents_graph.subjects(RDF.type, VOD.Incident))
        _incidents_graph.remove((None, None, None))
        _incidents_graph.serialize(destination=settings.incidents_path, format="turtle")
        _rebuild_query_graph()
    return len(incident_uris)


def get_incident(incident_id: str) -> Incident | None:
    incident_uri = VOD[f"incident-{incident_id}"]
    with _lock:
        if (incident_uri, RDF.type, VOD.Incident) not in _query_graph:
            return None
        caused_by = _query_graph.value(incident_uri, VOD.causedBy)
        fault_type = _query_graph.value(incident_uri, VOD.hasFaultType)
        occurred_at = _query_graph.value(incident_uri, VOD.occurredAt)
        symptoms = [str(s) for s in _query_graph.objects(incident_uri, VOD.hasSymptom)]
        similar_to = [
            _local_name(s) for s in _query_graph.objects(incident_uri, VOD.similarTo)
        ]
    return Incident(
        incident_id=incident_id,
        fault_type=_local_name(fault_type) if fault_type else "",
        caused_by=_local_name(caused_by) if caused_by else "",
        symptoms=symptoms,
        occurred_at=occurred_at,
        similar_to=similar_to,
    )


def get_topology() -> tuple[list[str], list[TopologyEdge]]:
    """Every vod:Service plus its dependsOn edges — asserted ones from
    the static graph, and any additional ones only reachable via the
    transitive closure (`inferred=True`), so a caller/human can see the
    reasoning actually doing something rather than just trusting it did.
    """
    with _lock:
        services = sorted(_local_name(s) for s in _query_graph.subjects(RDF.type, VOD.Service))
        asserted = {
            (_local_name(s), _local_name(o))
            for s, o in _static_graph.subject_objects(VOD.dependsOn)
        }
        all_edges = {
            (_local_name(s), _local_name(o))
            for s, o in _query_graph.subject_objects(VOD.dependsOn)
        }
    edges = [
        TopologyEdge(service=s, depends_on=o, inferred=(s, o) not in asserted)
        for s, o in sorted(all_edges)
    ]
    return services, edges


def is_loaded() -> bool:
    with _lock:
        return len(_static_graph) > 0


def _local_name(uri: URIRef | Literal) -> str:
    value = str(uri)
    return value.rsplit("#", 1)[-1]
