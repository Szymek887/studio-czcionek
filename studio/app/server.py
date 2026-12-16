"""Lokalny serwer aplikacji (tylko ten komputer). Uruchamiaj przez start.py."""
from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import traceback
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prompts  # noqa: E402
from store import DEFAULT_THEMES, Store, UserError  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
SENTENCES = json.loads((ROOT / "app" / "zdania.json").read_text(encoding="utf-8"))
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}
MAX_BODY = 8 * 1024 * 1024
APP = "studio-czcionek"
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data:; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")


def rating_file(store: Store, sid: str) -> bytes:
    """Jeden plik HTML z czcionkami w środku, do wysłania innym oceniającym."""
    data = store.rating(sid, SENTENCES)
    for f in data["fonts"]:
        f["src"] = "data:font/woff;base64," + base64.b64encode(store.font_path(sid, f["id"]).read_bytes()).decode()
    page = (WEB / "oceniajacy.html").read_text(encoding="utf-8")
    parts = {"/*CSS*/": (WEB / "base.css").read_text(encoding="utf-8") + (WEB / "review.css").read_text(encoding="utf-8"),
             "/*REVIEW*/": (WEB / "review.js").read_text(encoding="utf-8"),
             "/*DATA*/": "window.RATING = " + json.dumps(data, ensure_ascii=False).replace("<", "\\u003c") + ";"}
    for mark, content in parts.items():
        page = page.replace(mark, content)
    return page.encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    store: Store
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def reply(self, body: bytes, ctype: str, status: int = 200, filename: str | None = None):
        self.send_response(status)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith(("text/", "application/json")) else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def json(self, data, status: int = 200):
        self.reply(json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json", status)

    def local_request(self) -> bool:
        """Odrzuca żądania z innych stron otwartych w przeglądarce."""
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (origin is None or origin in {f"http://{h}" for h in hosts})

    def handle_safely(self, action):
        if not self.local_request():
            self.close_connection = True
            return self.json({"error": "Niedozwolone żądanie."}, 403)
        try:
            action()
        except UserError as e:
            self.json({"error": str(e)}, 400)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            traceback.print_exc()
            self.json({"error": "Coś poszło nie tak po stronie aplikacji. Szczegóły są w oknie terminala."}, 500)

    def do_GET(self):
        self.handle_safely(self.get)

    def do_POST(self):
        self.handle_safely(self.post)

    def get(self):
        path = urlsplit(self.path).path
        st = self.store
        if path == "/api/start":
            return self.json({"app": APP, "studies": st.list(), "defaultThemes": DEFAULT_THEMES})
        if m := re.fullmatch(r"/api/studies/(\w+)", path):
            return self.json(st.view(st.load(m[1])))
        if m := re.fullmatch(r"/api/studies/(\w+)/rating", path):
            return self.json(st.rating(m[1], SENTENCES))
        if m := re.fullmatch(r"/api/studies/(\w+)/ocena\.html", path):
            return self.reply(rating_file(st, m[1]), "text/html", filename=f"ocena-czcionek-{m[1]}.html")
        if m := re.fullmatch(r"/api/studies/(\w+)/sessions", path):
            return self.json(st.sessions(m[1]))
        if m := re.fullmatch(r"/api/studies/(\w+)/fonts/(\w+)\.woff", path):
            f = st.font_path(m[1], m[2])
            return self.reply(f.read_bytes(), "font/woff") if f.exists() else self.json({"error": "Nie ma takiej czcionki."}, 404)
        f = WEB / ("index.html" if path == "/" else path.lstrip("/"))
        if re.fullmatch(r"/|/[\w-]+\.(html|js|css)", path) and f.is_file():
            return self.reply(f.read_bytes(), TYPES[f.suffix])
        self.json({"error": "Nie ma takiej strony."}, 404)

    def post(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if not 0 <= length <= MAX_BODY:
            self.close_connection = True
            raise UserError("Ten tekst lub plik jest za duży.")
        raw = self.rfile.read(length)
        if (self.headers.get("Content-Type") or "").split(";")[0] != "application/json":
            raise UserError("Niepoprawne dane.")
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            raise UserError("Niepoprawne dane.")
        if not isinstance(body, dict):
            raise UserError("Niepoprawne dane.")
        path, st = urlsplit(self.path).path, self.store
        note = None
        if path == "/api/prompt":  # podgląd promptu przed zapisaniem badania
            return self.json({"prompt": prompts.part_prompt({"name": str(body.get("name", "")), "brief": str(body.get("brief", ""))}, 0)})
        if path == "/api/studies":
            study = st.create(body)
        elif m := re.fullmatch(r"/api/studies/(\w+)/setup", path):
            study = st.setup(m[1], body)
        elif m := re.fullmatch(r"/api/studies/(\w+)/delete", path):
            st.delete(m[1])
            return self.json({"ok": True})
        elif m := re.fullmatch(r"/api/studies/(\w+)/sessions", path):
            study = st.add_session(m[1], body)
        elif m := re.fullmatch(r"/api/studies/(\w+)/sessions/(\w+)/delete", path):
            study = st.delete_session(m[1], m[2])
        elif m := re.fullmatch(r"/api/studies/(\w+)/fonts/(\w+)/(reply|undo|skip|refuse)", path):
            sid, fid, action = m.groups()
            if action == "reply":
                study, note = st.add_reply(sid, fid, body.get("text"))
            elif action == "skip":
                study = st.skip(sid, fid, body.get("part"))
            else:
                study = getattr(st, action)(sid, fid)
        else:
            return self.json({"error": "Nie ma takiej strony."}, 404)
        self.json({**st.view(study), "note": note})


def make_server(data: Path, port: int) -> ThreadingHTTPServer:
    data.mkdir(parents=True, exist_ok=True)
    handler = type("BoundHandler", (Handler,), {"store": Store(data)})
    return ThreadingHTTPServer(("127.0.0.1", port), handler)


def already_running(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/start", timeout=1) as r:
            return json.load(r).get("app") == APP
    except (OSError, ValueError, AttributeError):
        return False


def main():
    ap = argparse.ArgumentParser(description="Studio czcionek")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--data", type=Path, default=ROOT / "dane")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    server = None
    for port in range(args.port, args.port + 10):
        if already_running(port):
            print(f"Aplikacja już działa: http://127.0.0.1:{port}")
            if not args.no_browser:
                webbrowser.open(f"http://127.0.0.1:{port}")
            return
        try:
            server = make_server(args.data, port)
            break
        except OSError:
            continue
    if not server:
        sys.exit("Nie znaleziono wolnego portu. Zamknij inne programy i spróbuj ponownie.")
    url = f"http://127.0.0.1:{server.server_address[1]}"
    print(f"Studio czcionek działa: {url}\nDane: {args.data}\nZostaw to okno otwarte. Aby zakończyć, zamknij je albo naciśnij Ctrl+C.", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
