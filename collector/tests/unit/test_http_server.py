import json
from http.server import BaseHTTPRequestHandler

import pytest

from src.infrastructure import http_server
from src.infrastructure.http_server import CollectorHttpServer


def render_metrics() -> bytes:
    return b"collector_test_metric 1.0\n"


class FakeHttpServer:
    def __init__(
        self,
        server_address: tuple[str, int],
        handler_class: type[BaseHTTPRequestHandler],
    ) -> None:
        self.server_address = server_address
        self.server_port = server_address[1]
        self.handler_class = handler_class
        self.served = False
        self.shutdown_called = False
        self.closed = False

    def serve_forever(self) -> None:
        self.served = True

    def shutdown(self) -> None:
        self.shutdown_called = True

    def server_close(self) -> None:
        self.closed = True


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> tuple[CollectorHttpServer, FakeHttpServer]:
    created_servers: list[FakeHttpServer] = []

    def make_server(
        server_address: tuple[str, int],
        handler_class: type[BaseHTTPRequestHandler],
    ) -> FakeHttpServer:
        fake_server = FakeHttpServer(server_address, handler_class)
        created_servers.append(fake_server)
        return fake_server

    monkeypatch.setattr(http_server, "HTTPServer", make_server)
    collector_server = CollectorHttpServer(5000, render_metrics, host="127.0.0.1")
    return collector_server, created_servers[0]


def handle_request(fake_server: FakeHttpServer, path: str) -> tuple[int, str, bytes]:
    handler = object.__new__(fake_server.handler_class)
    handler.path = path
    responses: list[tuple[int, str, bytes]] = []
    handler._write_response = lambda status, content_type, body: responses.append(
        (status, content_type, body)
    )

    handler.do_GET()

    return responses[0]


def test_serves_static_health_response(
    server: tuple[CollectorHttpServer, FakeHttpServer],
) -> None:
    _, fake_server = server

    status, content_type, body = handle_request(fake_server, "/health")

    assert status == 200
    assert content_type == "application/json"
    assert json.loads(body) == {"status": "healthy", "version": "1.0.0"}


def test_serves_rendered_prometheus_metrics(
    server: tuple[CollectorHttpServer, FakeHttpServer],
) -> None:
    _, fake_server = server

    status, content_type, body = handle_request(fake_server, "/metrics")

    assert status == 200
    assert content_type == "text/plain"
    assert body == b"collector_test_metric 1.0\n"


def test_returns_not_found_for_unknown_paths(
    server: tuple[CollectorHttpServer, FakeHttpServer],
) -> None:
    _, fake_server = server

    status, _, body = handle_request(fake_server, "/missing")

    assert status == 404
    assert body == b""


def test_starts_and_stops_the_http_server(
    server: tuple[CollectorHttpServer, FakeHttpServer],
) -> None:
    collector_server, fake_server = server

    collector_server.start()
    collector_server.stop()

    assert fake_server.served is True
    assert fake_server.shutdown_called is True
    assert fake_server.closed is True
