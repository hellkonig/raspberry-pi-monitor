import json
import logging
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

logger = logging.getLogger(__name__)


class CollectorHttpServer:
    """Serve collector health and Prometheus endpoints in a background thread."""

    def __init__(
        self,
        port: int,
        metrics_renderer: Callable[[], bytes],
        host: str = "0.0.0.0",
    ) -> None:
        """Configure the collector HTTP server.

        Args:
            port: TCP port on which to listen.
            metrics_renderer: Callable that renders the Prometheus endpoint payload.
            host: Interface on which to listen.
        """
        self._metrics_renderer = metrics_renderer
        self._server = HTTPServer((host, port), self._build_handler())
        self._thread: Thread | None = None

    @property
    def port(self) -> int:
        """Return the bound TCP port, including an OS-assigned ephemeral port."""
        return self._server.server_port

    def _build_handler(self) -> type[BaseHTTPRequestHandler]:
        metrics_renderer = self._metrics_renderer

        class RequestHandler(BaseHTTPRequestHandler):
            """Handle collector health and metrics requests."""

            def do_GET(self) -> None:
                """Serve one supported GET endpoint or return not found."""
                if self.path == "/health":
                    body = json.dumps({"status": "healthy", "version": "1.0.0"}).encode()
                    self._write_response(200, "application/json", body)
                elif self.path == "/metrics":
                    self._write_response(200, "text/plain", metrics_renderer())
                else:
                    self._write_response(404, "text/plain; charset=utf-8", b"")

            def _write_response(self, status: int, content_type: str, body: bytes) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: object) -> None:
                """Suppress the base handler's stderr request logging."""

        return RequestHandler

    def start(self) -> None:
        """Start serving requests in a daemon thread."""
        if self._thread is not None:
            raise RuntimeError("HTTP server has already been started")
        self._thread = Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        logger.info(f"Started HTTP server on port {self.port}")

    def stop(self) -> None:
        """Stop serving requests and release the listening socket."""
        if self._thread is not None:
            self._server.shutdown()
            self._thread.join()
            self._thread = None
        self._server.server_close()
        logger.info("Stopped HTTP server")
