from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="", extra="ignore")

    service_name: str = "knowledge-graph-service"
    environment: str = "local"

    # Static ontology + seed topology, committed to this repo — loaded
    # once at startup, never written to at runtime. See its own header
    # comment for the reasoning-approach decision (hand-rolled closure,
    # not a full OWL-RL reasoner).
    topology_path: str = "data/topology.ttl"

    # Dynamic incidents — NOT committed (see .gitignore), written to at
    # runtime (services/graph.py::add_incident) and reloaded on startup so
    # incident history survives a container restart. In docker-compose
    # this path is bind-mounted from vod-infra (same reasoning as
    # localstack-data/s3-backup there) — this file *is* the durable state;
    # losing it silently would repeat the S3-persistence mistake from
    # earlier in this project, not something to risk again here.
    incidents_path: str = "data/incidents.ttl"

    otel_exporter_otlp_endpoint: str = "http://jaeger:4317"
    otel_metrics_port: int = 9464


settings = Settings()
