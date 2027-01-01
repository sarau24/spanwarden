"""HTTP interface, so that programs in any language can use the guard.

Built on the standard library. It binds to localhost by default and offers no
TLS; put it behind a reverse proxy if it has to be reachable from elsewhere.
"""
from __future__ import annotations

import hmac
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .corpus import Document
from .pipeline import SpanWarden

MAX_BODY = 1_000_000


class BadRequest(ValueError):
    """The client sent something the API does not accept."""


def _string(body: dict[str, Any], key: str) -> str:
    value = body.get(key)
    if not isinstance(value, str):
        raise BadRequest("field %r must be a string" % key)
    return value


def handle(guard: SpanWarden, path: str, body: dict[str, Any]) -> dict[str, Any] | None:
    """Pure request logic, separate from the socket code. ``None`` means 404."""
    if path == "/v1/documents":
        rows = body.get("documents")
        if not isinstance(rows, list):
            raise BadRequest("field 'documents' must be a list")
        try:
            documents = [Document.from_dict(row) for row in rows]
        except ValueError as exc:
            raise BadRequest(str(exc)) from exc
        result = guard.guard_documents(documents)
        return {"documents": [d.to_dict() for d in result.documents],
                "masked_ids": result.masked_ids}
    if path == "/v1/prompt":
        return {"prompt": guard.guard_prompt(_string(body, "prompt"))}
    if path == "/v1/reply":
        session = body.get("session_id")
        if session is not None and not isinstance(session, str):
            raise BadRequest("field 'session_id' must be a string")
        return guard.guard_reply(_string(body, "reply"), session).to_dict()
    return None


def make_server(guard: SpanWarden, host: str = "127.0.0.1", port: int = 8088,
                token: str | None = None) -> ThreadingHTTPServer:
    """Create (but do not start) the server."""

    class Handler(BaseHTTPRequestHandler):
        server_version = "SpanWarden"
        timeout = 30

        def _send(self, status: int, payload: dict[str, Any]) -> None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _authorised(self) -> bool:
            if token is None:
                return True
            given = self.headers.get("Authorization", "")
            return hmac.compare_digest(given.encode(), ("Bearer " + token).encode())

        def do_GET(self) -> None:
            if self.path == "/health":
                self._send(200, {"status": "ok"})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self) -> None:
            if not self._authorised():
                self.close_connection = True
                return self._send(401, {"error": "missing or wrong token"})
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                length = -1
            if not 0 <= length <= MAX_BODY:
                self.close_connection = True
                return self._send(413, {"error": "body missing or too large"})
            try:
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise BadRequest("the body must be a JSON object")
                result = handle(guard, self.path, body)
            except ValueError as exc:      # includes JSON and Unicode errors
                return self._send(400, {"error": str(exc)})
            if result is None:
                return self._send(404, {"error": "not found"})
            self._send(200, result)

        def log_message(self, format: str, *args: Any) -> None:
            """Stay silent: request lines may end up in shared logs."""

    return ThreadingHTTPServer((host, port), Handler)
