"""Loopback-only theme shelf. The public gallery does not mount these routes."""
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

import my_themes as themes


def send(handler, body, mime="application/json; charset=utf-8", status=200):
    if not isinstance(body, bytes):
        body = json.dumps(body, ensure_ascii=False).encode()
    handler.send_response(status)
    handler.send_header("Content-Type", mime)
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    if handler.command != "HEAD":
        handler.wfile.write(body)


def route(handler):
    path = urlsplit(handler.path).path
    if path not in ("/themes", "/themes/") and not path.startswith(("/themes/", "/api/themes/")):
        return False
    host = handler.headers.get("Host")
    port = handler.server.server_port
    if host not in (f"localhost:{port}", f"127.0.0.1:{port}"):
        send(handler, {"error": "请从本机打开主题库。"}, status=403)
        return True
    try:
        if handler.command in ("GET", "HEAD"):
            if path in ("/themes", "/themes/"):
                page = Path(__file__).with_name("theme_shelf.html").read_bytes()
                token = getattr(handler.server, "token", "")
                send(handler, page.replace(b'__LOCAL_SESSION__', token.encode()), "text/html; charset=utf-8")
            elif path == "/api/themes/list":
                send(handler, {"items": themes.listing()})
            elif match := re.fullmatch(r"/themes/thumb/(TH-[0-9a-f]{20})/([012]\.jpg)", path):
                send(handler, (themes.root() / match[1] / match[2]).read_bytes(), "image/jpeg")
            else:
                send(handler, {"error": "主题页面不存在。"}, status=404)
        elif handler.command == "POST":
            if handler.headers.get("Origin") != "http://" + host:
                send(handler, {"error": "请从本机主题库提交。"}, status=403)
                return True
            size = int(handler.headers.get("Content-Length", "0"))
            if handler.headers.get_content_type() != "application/json" or not 0 < size <= 128000:
                raise ValueError("请提交有效的主题记录。")
            data = json.loads(handler.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("主题记录应为对象。")
            if path == "/api/themes/preview":
                send(handler, themes.preview(data))
            elif path == "/api/themes/save":
                send(handler, themes.save(data))
            elif path == "/api/themes/handoff":
                send(handler, themes.handoff(data.get("id"), data.get("quote")))
            elif path == "/api/themes/relink":
                send(handler, themes.relink(data))
            else:
                send(handler, {"error": "主题操作不存在。"}, status=404)
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
        pass
    except (OSError, ValueError, TypeError) as exc:
        send(handler, {"error": str(exc)}, status=400)
    return True
