"""Small fake servers for end-to-end tests: Telegram Bot API and OpenAI Responses API.

The real bot code talks to them over HTTP, exactly as it would talk to the real services.
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl


class _Server:
    def __init__(self) -> None:
        handler = type("Handler", (_Handler,), {"owner": self})
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()

    def handle(self, path: str, params: dict) -> tuple[int, dict]:
        raise NotImplementedError


class _Handler(BaseHTTPRequestHandler):
    owner: _Server

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        if "json" in (self.headers.get("Content-Type") or ""):
            params = json.loads(body or "{}")
        else:
            params = {k: _maybe_json(v) for k, v in parse_qsl(body)}
        status, payload = self.owner.handle(self.path, params)
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST

    def log_message(self, *args) -> None:
        pass


def _maybe_json(value: str):
    if value[:1] in "{[":
        try:
            return json.loads(value)
        except ValueError:
            pass
    return value


class FakeTelegram(_Server):
    """Bot API: getUpdates hands out queued messages, sendMessage is recorded."""

    def __init__(self) -> None:
        self.updates: list[dict] = []
        self.sent: list[dict] = []
        self.blocked_chats: set[int] = set()
        self.failing_sends = 0  # next N sendMessage calls fail like a network hiccup
        self.served_update_id = 0
        self._next_id = 1
        self._lock = threading.Lock()
        super().__init__()

    @property
    def api_url(self) -> str:
        return self.url + "/bot"

    def push(self, text: str, user_id: int = 111, chat_id: int | None = None,
             first_name: str = "Lisa", chat_type: str = "private") -> int:
        chat_id = user_id if chat_id is None else chat_id
        with self._lock:
            update_id = self._next_id
            self._next_id += 1
            entities = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}] if text.startswith("/") else []
            self.updates.append({
                "update_id": update_id,
                "message": {
                    "message_id": update_id, "date": int(time.time()), "text": text, "entities": entities,
                    "from": {"id": user_id, "is_bot": False, "first_name": first_name},
                    "chat": {"id": chat_id, "type": chat_type, "first_name": first_name},
                },
            })
        return update_id

    def handle(self, path: str, params: dict) -> tuple[int, dict]:
        method = path.rsplit("/", 1)[-1]
        if method == "getMe":
            return 200, {"ok": True, "result": {"id": 999, "is_bot": True, "first_name": "Agentin Sprotte",
                                                "username": "AgentinSprotteBot"}}
        if method == "getUpdates":
            offset = int(params.get("offset") or 0)
            with self._lock:
                # like Telegram: an offset confirms (forgets) all older updates
                self.updates = [u for u in self.updates if u["update_id"] >= offset]
                result = list(self.updates)
                if result:
                    self.served_update_id = max(self.served_update_id, result[-1]["update_id"])
            if not result:
                time.sleep(0.05)
            return 200, {"ok": True, "result": result}
        if method == "sendMessage":
            chat_id = int(params["chat_id"])
            if self.failing_sends:
                self.failing_sends -= 1
                return 502, {"ok": False, "error_code": 502, "description": "Bad Gateway"}
            if chat_id in self.blocked_chats:
                return 403, {"ok": False, "error_code": 403, "description": "Forbidden: bot was blocked by the user"}
            with self._lock:
                self.sent.append(params)
            return 200, {"ok": True, "result": {"message_id": 10_000 + len(self.sent), "date": int(time.time()),
                                                "chat": {"id": chat_id, "type": "private"}, "text": params["text"]}}
        return 200, {"ok": True, "result": True}


class FakeOpenAI(_Server):
    """Responses API: answers with a fixed verdict, or fails when `fail` is set."""

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.verdict = {"closed": True, "reason": "Am Sonntag ist das Hallenbad laut Hinweis geschlossen."}
        self.fail = False
        super().__init__()

    def handle(self, path: str, params: dict) -> tuple[int, dict]:
        self.requests.append({"path": path, **params})
        if self.fail:
            return 500, {"error": {"message": "server down", "type": "server_error"}}
        return 200, {
            "id": "resp_1", "object": "response", "created_at": int(time.time()), "status": "completed",
            "model": params.get("model"), "service_tier": "priority", "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
            "output": [{
                "type": "message", "id": "msg_1", "status": "completed", "role": "assistant",
                "content": [{"type": "output_text", "text": json.dumps(self.verdict), "annotations": []}],
            }],
        }
