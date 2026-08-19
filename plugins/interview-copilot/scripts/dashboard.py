from __future__ import annotations

import json
import secrets
import threading
import time
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import core


PLUGIN_ROOT = Path(__file__).resolve().parents[1]
ASSETS = PLUGIN_ROOT / "assets"
TOKEN = secrets.token_urlsafe(24)
MAX_BODY = 20 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    server_version = "InterviewCopilot/0.1"

    def log_message(self, fmt: str, *args) -> None:
        # Do not log request bodies, resume text, or transcript content.
        print(f"[{self.log_date_time_string()}] {self.command} {urlparse(self.path).path}")

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:")
        super().end_headers()

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            html = (ASSETS / "dashboard.html").read_text(encoding="utf-8").replace("__TOKEN__", TOKEN)
            self._bytes(HTTPStatus.OK, html.encode("utf-8"), "text/html; charset=utf-8")
        elif path == "/assets/dashboard.css":
            self._file(ASSETS / "dashboard.css", "text/css; charset=utf-8")
        elif path == "/assets/dashboard.js":
            self._file(ASSETS / "dashboard.js", "application/javascript; charset=utf-8")
        elif path == "/api/health":
            self._json(HTTPStatus.OK, {"ok": True})
        elif path == "/api/snapshot":
            self._json(HTTPStatus.OK, core.snapshot())
        else:
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_POST(self) -> None:
        if self.headers.get("X-Interview-Token") != TOKEN:
            self._json(HTTPStatus.FORBIDDEN, {"error": "invalid local session token"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        if length > MAX_BODY:
            self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "文件不能超过20MB"})
            return
        path = urlparse(self.path).path
        try:
            if path == "/api/positions":
                data = self._read_json(length)
                result = core.create_position(str(data.get("title", "")), str(data.get("jd_text", "")))
            elif path == "/api/candidates/upload":
                query = parse_qs(urlparse(self.path).query)
                position_id = query.get("position_id", [""])[0]
                name = query.get("name", [""])[0]
                filename = unquote(self.headers.get("X-Filename", "resume.txt"))
                safe_name = Path(filename).name
                temp_dir = core.APP_HOME / "uploads"
                temp_dir.mkdir(parents=True, exist_ok=True)
                temp_path = temp_dir / f"{secrets.token_hex(8)}-{safe_name}"
                temp_path.write_bytes(self.rfile.read(length))
                try:
                    result = core.add_candidate(position_id, name or Path(safe_name).stem, temp_path)
                finally:
                    temp_path.unlink(missing_ok=True)
            elif path == "/api/interviews":
                data = self._read_json(length)
                result = core.create_meeting(
                    str(data.get("candidate_id", "")), str(data.get("subject", "")),
                    str(data.get("start_at", "")), str(data.get("end_at", "")), bool(data.get("consent_confirmed")),
                )
            elif path.startswith("/api/interviews/") and path.endswith("/sync"):
                result = core.sync_meeting(path.split("/")[3])
            elif path.startswith("/api/interviews/") and path.endswith("/decision"):
                data = self._read_json(length)
                result = core.save_decision(path.split("/")[3], str(data.get("decision", "")), str(data.get("note", "")))
            elif path.startswith("/api/questions/"):
                data = self._read_json(length)
                result = core.update_question(path.split("/")[3], str(data.get("status", "pending")), str(data.get("note", "")))
            elif path.startswith("/api/positions/") and path.endswith("/close"):
                result = core.close_position(path.split("/")[3])
            elif path.startswith("/api/positions/") and path.endswith("/extend"):
                result = core.extend_retention(path.split("/")[3])
            else:
                self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return
            self._json(HTTPStatus.OK, {"ok": True, "result": result})
        except Exception as error:
            self._json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(error)})

    def _read_json(self, length: int) -> dict:
        value = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        if not isinstance(value, dict):
            raise ValueError("JSON body must be an object")
        return value

    def _file(self, path: Path, content_type: str) -> None:
        if not path.is_file():
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        self._bytes(HTTPStatus.OK, path.read_bytes(), content_type)

    def _json(self, status: HTTPStatus, value: dict) -> None:
        self._bytes(status, json.dumps(value, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _bytes(self, status: HTTPStatus, data: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def due_for_sync(interview: dict) -> bool:
    if interview.get("status") not in {"scheduled", "waiting_recording", "processing"}:
        return False
    try:
        end = datetime.fromisoformat(str(interview["end_at"]).replace("Z", "+00:00"))
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        return end <= datetime.now(timezone.utc)
    except (ValueError, TypeError):
        return False


def poller(stop: threading.Event) -> None:
    while not stop.wait(120):
        try:
            for interview in core.snapshot()["interviews"]:
                if due_for_sync(interview):
                    try:
                        core.sync_meeting(interview["id"])
                    except Exception:
                        pass
        except Exception:
            pass


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    if host not in {"127.0.0.1", "localhost"}:
        raise ValueError("为保护候选人资料，面板只允许绑定到本机")
    core.connect().close()
    stop = threading.Event()
    worker = threading.Thread(target=poller, args=(stop,), daemon=True)
    worker.start()
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Interview Copilot dashboard: http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    finally:
        stop.set()
        server.server_close()
