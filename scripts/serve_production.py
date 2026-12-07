#!/usr/bin/env python3
"""
ClinicQ Production Web Server (Simulates Nginx Production Container)
Serves frontend/dist with the exact HTTP security headers from frontend/nginx.conf,
reverse-proxies /api requests to http://127.0.0.1:8000, and routes SPA navigation to index.html.
"""

import os
import sys
import mimetypes
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.request
import urllib.error
from urllib.parse import urlparse

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
except ImportError:
    pass


def _resolve_supabase_host() -> str:
    host = (os.getenv("SUPABASE_HOST") or "").strip()
    if host:
        return host
    sb_url = (os.getenv("SUPABASE_URL") or os.getenv("VITE_SUPABASE_URL") or "").strip()
    if sb_url:
        parsed = urlparse(sb_url)
        if parsed.netloc:
            return parsed.netloc
    raise RuntimeError(
        "SUPABASE_HOST, SUPABASE_URL, or VITE_SUPABASE_URL must be set to configure strict CSP origins."
    )


DIST_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend", "dist"))
BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")
SUPABASE_HOST = _resolve_supabase_host()

CSP_HEADER = (
    "default-src 'self'; "
    "script-src 'self' https://challenges.cloudflare.com; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' data: https://fonts.gstatic.com; "
    "img-src 'self' data:; "
    f"connect-src 'self' https://{SUPABASE_HOST} wss://{SUPABASE_HOST} https://challenges.cloudflare.com; "
    "frame-src https://challenges.cloudflare.com; "
    "frame-ancestors 'none'; "
    "object-src 'none';"
)

class NginxSimulatorHandler(BaseHTTPRequestHandler):
    def send_security_headers(self, content_type="text/html; charset=utf-8"):
        self.send_header("Content-Type", content_type)
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains; preload")
        self.send_header("Content-Security-Policy", CSP_HEADER)

    def do_GET(self):
        # 1. Reverse proxy /api to backend
        if self.path.startswith("/api/"):
            target_url = f"{BACKEND_URL}{self.path}"
            req = urllib.request.Request(target_url, headers={k: v for k, v in self.headers.items() if k.lower() != 'host'})
            try:
                with urllib.request.urlopen(req) as resp:
                    self.send_response(resp.status)
                    for k, v in resp.headers.items():
                        self.send_header(k, v)
                    self.end_headers()
                    self.wfile.write(resp.read())
            except urllib.error.HTTPError as e:
                self.send_response(e.code)
                for k, v in e.headers.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(e.read())
            except Exception as e:
                self.send_response(502)
                self.end_headers()
                self.wfile.write(f"Bad Gateway: {e}".encode())
            return

        # 2. Static files from dist
        clean_path = self.path.split("?")[0].lstrip("/")
        file_path = os.path.join(DIST_DIR, clean_path)

        if clean_path and os.path.isfile(file_path):
            mime_type, _ = mimetypes.guess_type(file_path)
            mime_type = mime_type or "application/octet-stream"
            try:
                with open(file_path, "rb") as f:
                    content = f.read()
                self.send_response(200)
                self.send_security_headers(mime_type)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
            except Exception as e:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(str(e).encode())
            return

        # 3. SPA Fallback: serve index.html for all non-file routes
        index_file = os.path.join(DIST_DIR, "index.html")
        try:
            with open(index_file, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_security_headers("text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        except Exception as e:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(f"Index not found: {e}".encode())

    def do_POST(self):
        self.proxy_request("POST")

    def do_PATCH(self):
        self.proxy_request("PATCH")

    def do_DELETE(self):
        self.proxy_request("DELETE")

    def proxy_request(self, method):
        if not self.path.startswith("/api/"):
            self.send_response(405)
            self.end_headers()
            return

        target_url = f"{BACKEND_URL}{self.path}"
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length > 0 else None

        req = urllib.request.Request(
            target_url,
            data=body,
            headers={k: v for k, v in self.headers.items() if k.lower() != 'host'},
            method=method
        )
        try:
            with urllib.request.urlopen(req) as resp:
                self.send_response(resp.status)
                for k, v in resp.headers.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(resp.read())
        except urllib.error.HTTPError as e:
            self.send_response(e.code)
            for k, v in e.headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(e.read())
        except Exception as e:
            self.send_response(502)
            self.end_headers()
            self.wfile.write(f"Bad Gateway: {e}".encode())

def run_server(port=3000):
    server_address = ("127.0.0.1", port)
    httpd = HTTPServer(server_address, NginxSimulatorHandler)
    print(f"ClinicQ Production Server running at http://127.0.0.1:{port} (serving {DIST_DIR})")
    httpd.serve_forever()

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    run_server(port)
