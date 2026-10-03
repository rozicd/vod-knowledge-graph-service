from fastapi import FastAPI
from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.exporter.prometheus import PrometheusMetricReader
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import start_http_server

from knowledge_graph_service.config import settings


def setup_telemetry(app: FastAPI | None = None) -> None:
    """Wire up traces (OTLP -> Jaeger) and metrics (OTel SDK -> Prometheus
    scrape endpoint), same pattern as every other service.

    The simplest `setup_telemetry` in this project: no `BotocoreInstrumentor`
    (no AWS, like agent-service) and no `HTTPXClientInstrumentor` either —
    unlike every other service, this one makes zero outbound network calls
    at all. Its whole job is an in-process rdflib graph (services/graph.py);
    the only thing worth tracing is FastAPI's own request handling.
    """
    resource = Resource.create(
        {
            "service.name": settings.service_name,
            "deployment.environment": settings.environment,
        }
    )

    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(
        BatchSpanProcessor(
            OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint, insecure=True)
        )
    )
    trace.set_tracer_provider(tracer_provider)

    reader = PrometheusMetricReader()
    meter_provider = MeterProvider(resource=resource, metric_readers=[reader])
    metrics.set_meter_provider(meter_provider)
    start_http_server(port=settings.otel_metrics_port)

    if app is not None:
        FastAPIInstrumentor.instrument_app(app)
