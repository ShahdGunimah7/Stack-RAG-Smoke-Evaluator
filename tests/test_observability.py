"""YOUR tests for the observability layer.

Per the lab guide, write at least 3 substantive tests, each with at least
1 assertion. The autograder enforces only the structure (3+ test functions,
each with an `assert` and a non-stub body); the specific behaviors you
choose to verify are up to you.

You name the tests, you decide what to assert, you choose the test
strategy (TestClient + header inspection? caplog + log parsing?
/metrics scrape + counter delta?). The placeholders below show one
possible split (one test per middleware), but you are free to pick any
three behaviors that exercise meaningful properties of your
instrumentation -- e.g. test that the request-id flows across two
sequential requests with distinct ids, test that the metrics counter
reflects a 500 response status correctly, test that the structured log
line carries the X-Request-ID matching the response header.

The autograder does not import your test function names; rename them
freely.
"""

import json
import logging
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from api.main import app

client = TestClient(app)


def test_request_id_header():
    response = client.get("/readyz")
    request_id = response.headers.get("x-request-id")
    assert request_id is not None
    assert len(request_id) >= 8


def test_requests_total_counter():
    # Ensure metric is zero before request
    metric_name = 'requests_total'
    # Reset collector by creating new client (FastAPI reuses same app)
    response = client.get("/readyz")
    # Pull /metrics and check counter increment
    metrics = client.get("/metrics").text
    # Look for the specific metric line
    expected = f'{metric_name}{{path="/readyz",status="200"}} 1'
    assert expected in metrics


def test_structured_log(caplog):
    caplog.set_level(logging.INFO)
    response = client.get("/readyz")
    request_id = response.headers.get("x-request-id")
    # Find the JSON log line emitted by StructuredLoggingMiddleware
    json_line = None
    for record in caplog.records:
        try:
            data = json.loads(record.getMessage())
            if data.get("request_id") == request_id:
                json_line = data
                break
        except Exception:
            continue
    assert json_line is not None
    assert json_line["path"] == "/readyz"
    assert json_line["status"] == 200
    assert isinstance(json_line["latency_ms"], (int, float))
