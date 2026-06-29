"""Observability layer for the M10 backend.

This module is where you (the learner) declare the three Prometheus metric
families and implement the three ASGI middleware classes that the autograder
exercises through the FastAPI app.

What lives here, and why:

  - Three metric families. A counter for request volume by (path, status), a
    histogram for request latency by path, and a gauge for in-flight requests.
    Together they answer "how much traffic, how slow, how concurrent."

  - Three middlewares. A request-id layer that attaches a per-request
    correlation id to the response and to the logging context. A
    structured-logging layer that emits one JSON line per response. A metrics
    layer that increments the counter, observes the latency histogram, and
    brackets the request with the in-flight gauge.

  Ordering matters: request-id is outermost (so it wraps the logging line),
  logging is middle, metrics is innermost (closest to the route).

Where to put what:

  - Declarations at MODULE SCOPE. If you declare a Counter / Histogram / Gauge
    inside a function or inside a middleware __call__, you will hit
    `Duplicated timeseries in CollectorRegistry` on the second request --
    every request re-runs the function. Module scope means the registry sees
    the declaration once at import time.

  - Label cardinality matters. The Lab's `requests_total` Counter uses
    exactly two labels: {path, status}. Do NOT add user-id, query-text,
    full-URL, or any other unbounded label.

Methodology pointers:

  - Reading sections 6-10 cover middleware, metric types, label cardinality.
  - See Common Pitfalls #1-#4 in the lab guide.
"""

import uuid
import time
import json
import logging
from contextvars import ContextVar
from prometheus_client import Counter, Histogram, Gauge

# Metric declarations at module scope.
# Counter for total requests, labeled by path and HTTP status code.
requests_total = Counter(
    "requests_total",
    "Total number of HTTP requests",
    ["path", "status"],
)
# Histogram for request latency (seconds), labeled by path. Use default buckets.
request_latency_seconds = Histogram(
    "request_latency_seconds",
    "HTTP request latency in seconds",
    ["path"],
)
# Gauge for current inflight requests.
inflight_requests = Gauge(
    "inflight_requests",
    "Number of in‑flight HTTP requests",
)

# Context variable to propagate request ID across middleware layers.
request_id_var: ContextVar[str] = ContextVar("request_id")


class RequestIdMiddleware:
    """ASGI middleware that generates a UUID request ID per request.

    The ID is stored in a ContextVar so later middlewares can retrieve it, and it is
    added to the response headers as ``X-Request-ID``.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        # Only handle HTTP requests.
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        req_id = uuid.uuid4().hex
        token = request_id_var.set(req_id)
        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = message.setdefault("headers", [])
                # Insert X-Request-ID header (bytes).
                headers.append((b"x-request-id", req_id.encode()))
            await send(message)
        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            request_id_var.reset(token)


class StructuredLoggingMiddleware:
    """Logs a single JSON line per request with request ID, path, status, latency.
    """

    def __init__(self, app):
        self.app = app
        self.logger = logging.getLogger("m11.api")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        start = time.time()
        status_code = None
        async def send_wrapper(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)
        await self.app(scope, receive, send_wrapper)
        elapsed_ms = (time.time() - start) * 1000
        log_entry = {
            "request_id": request_id_var.get(""),
            "path": scope.get("path", ""),
            "status": status_code,
            "latency_ms": round(elapsed_ms, 2),
        }
        # Emit a single JSON line.
        self.logger.info(json.dumps(log_entry))


class MetricsMiddleware:
    """Collect Prometheus metrics for each request.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        inflight_requests.inc()
        start = time.time()
        status_code = None
        async def send_wrapper(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)
        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            elapsed = time.time() - start
            path = scope.get("path", "")
            # Increment counters and observe latency.
            if status_code is not None:
                requests_total.labels(path=path, status=str(status_code)).inc()
                request_latency_seconds.labels(path=path).observe(elapsed)
            inflight_requests.dec()

# TODO: declare the three metric families at module scope.
#
#   requests_total           — Counter, labels (path, status)
#   request_latency_seconds  — Histogram, label (path); use the default
#                              Prometheus latency buckets.
#   inflight_requests        — Gauge, no labels.
#
# Do not over-label — see the cardinality discussion in the M11 reading.
#
#   requests_total           — Counter, labels (path, status)
#   request_latency_seconds  — Histogram, label (path); use the default
#                              Prometheus latency buckets.
#   inflight_requests        — Gauge, no labels.
#
# Do not over-label — see the cardinality discussion in the M11 reading.


# TODO: implement RequestIdMiddleware (ASGI middleware class).
#
#   - __init__(self, app): store app.
#   - __call__(self, scope, receive, send): generate a request id, store it
#     somewhere the logging layer can read (a ContextVar is the standard
#     pattern), and arrange for the outbound response to carry an
#     `X-Request-ID` header.
#
#   The autograder asserts the response header is present and at least 8
#   characters long.
#
#   - __init__(self, app): store app.
#   - __call__(self, scope, receive, send): generate a request id, store it
#     somewhere the logging layer can read (a ContextVar is the standard
#     pattern), and arrange for the outbound response to carry an
#     `X-Request-ID` header.
#
#   The autograder asserts the response header is present and at least 8
#   characters long.


# TODO: implement StructuredLoggingMiddleware (ASGI middleware class).
#
#   - On response, emit one JSON line containing the keys:
#       request_id, path, status, latency_ms
#     plus any other keys you find useful. The autograder asserts the four
#     keys above are present and parseable as JSON.
#
#   - On response, emit one JSON line containing the keys:
#       request_id, path, status, latency_ms
#     plus any other keys you find useful. The autograder asserts the four
#     keys above are present and parseable as JSON.


# TODO: implement MetricsMiddleware (ASGI middleware class).
#
#   - On request: increment inflight_requests.
#   - Around the route handler: time the request.
#   - On response: increment requests_total with the (path, status) label
#     pair, observe the latency histogram, decrement inflight_requests.
#
# Do not include high-cardinality labels (no user id, no query string).
#
#   - On request: increment inflight_requests.
#   - Around the route handler: time the request.
#   - On response: increment requests_total with the (path, status) label
#     pair, observe the latency histogram, decrement inflight_requests.
#
#   Do not include high-cardinality labels (no user id, no query string).
