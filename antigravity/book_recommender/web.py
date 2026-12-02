"""Built-in HTTP server providing the Web UI and JSON REST API."""

from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from typing import Any
from urllib.parse import urlparse
import webbrowser

from book_recommender.genres import serialize_genre_tree
from book_recommender.recommender import (
    BookRecommender,
    NoAvailableBooksError,
    resolve_api_key,
)
from book_recommender.storage import ReadingLogStorage

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
}


def make_handler(storage: ReadingLogStorage, recommender: BookRecommender):
    """Create a request handler bound to the given storage and recommender."""

    class AppHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, status: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_static(self, rel_path: str) -> None:
            safe_rel = rel_path.lstrip("/") or "index.html"
            target = (STATIC_DIR / safe_rel).resolve()
            if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
                return
            mime = MIME_TYPES.get(target.suffix, "application/octet-stream")
            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/api/genres":
                self._send_json(HTTPStatus.OK, serialize_genre_tree())
                return

            if path == "/api/logs":
                entries = [e.to_dict() for e in storage.load_entries()]
                self._send_json(HTTPStatus.OK, {"entries": entries})
                return

            if path == "/api/config":
                api_key, api_mode = resolve_api_key(storage)
                masked = (
                    f"{api_key[:4]}...{api_key[-4:]}"
                    if len(api_key) > 8
                    else ("설정됨" if api_key else "")
                )
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "has_api_key": bool(api_key),
                        "masked_api_key": masked,
                        "api_mode": api_mode,
                    },
                )
                return

            if path == "/" or path.startswith("/styles.css") or path.startswith("/app.js"):
                self._send_static(path)
                return

            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            try:
                body = self._read_json_body()
            except json.JSONDecodeError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "잘못된 JSON 요청입니다."})
                return

            if path == "/api/recommend":
                genre_id = str(body.get("genre_id", "")).strip()
                api_mode = body.get("api_mode")
                if not genre_id:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "장르를 선택해 주세요."})
                    return
                try:
                    outcome = recommender.recommend(genre_id=genre_id, api_mode=api_mode)
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except NoAvailableBooksError as exc:
                    self._send_json(HTTPStatus.CONFLICT, {"error": str(exc)})
                    return

                self._send_json(
                    HTTPStatus.OK,
                    {
                        "book": outcome.book.to_dict(),
                        "log_entry": outcome.log_entry.to_dict(),
                        "fallback_reason": outcome.fallback_reason,
                    },
                )
                return

            if path == "/api/config":
                nl_api_key = str(body.get("nl_api_key", ""))
                api_mode = str(body.get("api_mode", "auto"))
                existing_key, _ = resolve_api_key(storage)
                if body.get("keep_existing_key") and not nl_api_key.strip():
                    nl_api_key = existing_key
                saved = storage.save_config(nl_api_key=nl_api_key, api_mode=api_mode)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "has_api_key": bool(saved["nl_api_key"]),
                        "api_mode": saved["api_mode"],
                    },
                )
                return

            if path.startswith("/api/logs/") and path.endswith("/read"):
                parts = path.strip("/").split("/")
                if len(parts) != 4:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "잘못된 경로입니다."})
                    return
                entry_id = parts[2]
                review = str(body.get("review", ""))
                try:
                    updated = storage.mark_as_read(entry_id=entry_id, review=review)
                except ValueError as exc:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                    return
                self._send_json(HTTPStatus.OK, {"entry": updated.to_dict()})
                return

            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")

    return AppHandler


def run_web_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    open_browser: bool = True,
) -> None:
    """Start the local web server until interrupted."""
    storage = ReadingLogStorage()
    recommender = BookRecommender(storage=storage)
    server = ThreadingHTTPServer((host, port), make_handler(storage, recommender))
    url = f"http://{host}:{port}"
    print(f"도서 추천 프로그램이 실행 중입니다: {url}")
    print("종료하려면 Ctrl+C를 누르세요.")

    browser_timer: threading.Timer | None = None
    if open_browser:
        browser_timer = threading.Timer(0.6, lambda: webbrowser.open(url))
        browser_timer.daemon = True
        browser_timer.start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n서버를 종료합니다.")
    finally:
        if browser_timer is not None:
            browser_timer.cancel()
        server.server_close()
