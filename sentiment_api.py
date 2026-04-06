import os
import time

from flask import Flask, Response, g, jsonify, request

from sentiment_service import sentiment_analyzer

try:
    from prometheus_client import (
        CONTENT_TYPE_LATEST,
        CollectorRegistry,
        Counter as PromCounter,
        Gauge,
        Histogram,
        generate_latest,
    )
except Exception:  # pragma: no cover - optional dependency
    CONTENT_TYPE_LATEST = "text/plain; version=0.0.4; charset=utf-8"
    CollectorRegistry = None
    PromCounter = None
    Gauge = None
    Histogram = None
    generate_latest = None

app = Flask(__name__)

telemetry_enabled = False

if PromCounter and Histogram and Gauge and CollectorRegistry:
    metrics_registry = CollectorRegistry(auto_describe=True)
    http_requests_total_metric = PromCounter(
        "sentiment_http_requests_total",
        "Total HTTP requests in sentiment service.",
        ("method", "endpoint", "status"),
        registry=metrics_registry,
    )
    http_request_duration_metric = Histogram(
        "sentiment_http_request_duration_seconds",
        "HTTP request duration in sentiment service.",
        ("method", "endpoint"),
        registry=metrics_registry,
    )
    service_info_metric = Gauge(
        "sentiment_service_info",
        "Sentiment service info labels.",
        ("service", "model"),
        registry=metrics_registry,
    )
    service_info_metric.labels("topicflow-sentiment", os.getenv("SENTIMENT_MODEL", "unknown")).set(1)
else:
    metrics_registry = None
    http_requests_total_metric = None
    http_request_duration_metric = None
    service_info_metric = None


def configure_telemetry(flask_app):
    global telemetry_enabled
    otel_endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not otel_endpoint:
        telemetry_enabled = False
        return

    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.instrumentation.flask import FlaskInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except Exception:
        telemetry_enabled = False
        return

    service_name = os.getenv("OTEL_SERVICE_NAME", "topicflow-sentiment")
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    processor = BatchSpanProcessor(OTLPSpanExporter(endpoint=otel_endpoint))
    provider.add_span_processor(processor)
    trace.set_tracer_provider(provider)
    FlaskInstrumentor().instrument_app(flask_app)
    telemetry_enabled = True


configure_telemetry(app)


@app.before_request
def track_request_start():
    g.request_started = time.perf_counter()


@app.after_request
def collect_metrics(response):
    endpoint_name = request.endpoint or "unknown"
    method_name = request.method
    status_code = str(response.status_code)

    if http_requests_total_metric:
        http_requests_total_metric.labels(method_name, endpoint_name, status_code).inc()

    request_started = getattr(g, "request_started", None)
    if http_request_duration_metric and request_started is not None:
        duration = max(0.0, time.perf_counter() - request_started)
        http_request_duration_metric.labels(method_name, endpoint_name).observe(duration)
    return response


@app.route("/", methods=["GET"])
def root():
    return jsonify({"service": "sentiment-api", "status": "ok"}), 200


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": "sentiment-api", "telemetry_enabled": telemetry_enabled}), 200


@app.route("/info", methods=["GET"])
def info():
    payload = sentiment_analyzer.get_info()
    payload["service"] = "sentiment-api"
    payload["model_name"] = os.getenv("SENTIMENT_MODEL", payload.get("model_name"))
    return jsonify(payload), 200


@app.route("/analyze", methods=["POST"])
def analyze():
    data = request.get_json(silent=True) or {}
    text_value = (data.get("text") or "").strip()
    analysis = sentiment_analyzer.analyze(text_value)
    return jsonify({"analysis": analysis}), 200


@app.route("/metrics", methods=["GET"])
def metrics():
    if not generate_latest:
        payload = "# metrics backend is unavailable\n"
        return Response(payload, status=200, mimetype="text/plain")
    return Response(generate_latest(metrics_registry), status=200, mimetype=CONTENT_TYPE_LATEST)


if __name__ == "__main__":
    app.run(
        host=os.getenv("SENTIMENT_HOST", "0.0.0.0"),
        port=int(os.getenv("SENTIMENT_PORT", "5001")),
        debug=os.getenv("SENTIMENT_DEBUG", "0") == "1",
    )
