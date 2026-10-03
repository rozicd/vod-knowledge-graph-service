from fastapi import FastAPI

from knowledge_graph_service.api.routes.health import router as health_router
from knowledge_graph_service.api.routes.incidents import router as incidents_router
from knowledge_graph_service.api.routes.sparql import router as sparql_router
from knowledge_graph_service.api.routes.topology import router as topology_router
from knowledge_graph_service.config import settings
from knowledge_graph_service.services.graph import load_graph
from knowledge_graph_service.telemetry import setup_telemetry

app = FastAPI(title=settings.service_name)

setup_telemetry(app)

# Unlike every other service, this one has real state to load before it
# can serve anything meaningful — /topology and /sparql would just query
# an empty graph otherwise. See services/graph.py::load_graph.
load_graph()

# No CORSMiddleware yet — no frontend consumer (no topology visualization
# panel built), same "add it when something actually needs it" call
# agent-service made.

app.include_router(health_router)
app.include_router(topology_router)
app.include_router(sparql_router)
app.include_router(incidents_router)
