"""Production-grade REST backend exposing workflow execution, HITL approval, and audit traces."""

from __future__ import annotations

import json
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .agent import DecisionSupportAgent


def create_app_server(
    agent: DecisionSupportAgent | None = None,
    host: str = "127.0.0.1",
    port: int = 8080,
) -> ThreadingHTTPServer:
    """Create a threaded REST server for enterprise workflow orchestration."""
    shared_agent = agent or DecisionSupportAgent()

    class RequestHandler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, indent=2).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/health":
                self._send_json(HTTPStatus.OK, {"status": "ok", "tables": sorted(shared_agent.schema)})
                return
            if self.path.startswith("/traces/"):
                session_id = self.path.split("/traces/", 1)[1]
                events = shared_agent.traces.for_session(session_id)
                self._send_json(HTTPStatus.OK, {"session_id": session_id, "events": events})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})

        def do_POST(self) -> None:  # noqa: N802
            try:
                body = self._read_json()
            except json.JSONDecodeError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})
                return

            if self.path == "/workflows/query":
                query_text = str(body.get("query", "")).strip()
                if not query_text:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "'query' is required"})
                    return
                session = shared_agent.start_workflow(query_text)
                self._send_json(HTTPStatus.OK, asdict(session))
                return

            if self.path == "/workflows/approve":
                session_id = str(body.get("session_id", ""))
                approved = bool(body.get("approved", False))
                note = str(body.get("note", ""))
                try:
                    session = shared_agent.approve_checkpoint(session_id, approved, note)
                except (KeyError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._send_json(HTTPStatus.OK, asdict(session))
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})

    return ThreadingHTTPServer((host, port), RequestHandler)
