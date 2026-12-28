import json
import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOGS = []

class AuditHandler(BaseHTTPRequestHandler):
    def _send_json(self, status, data):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode("utf-8"))

    def do_POST(self):
        if self.path == "/logs":
            content_len = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(content_len)) if content_len > 0 else {}
            body["timestamp"] = datetime.datetime.now().isoformat()
            LOGS.append(body)
            print(f"[AUDIT] {body}")
            self._send_json(201, {"status": "LOGGED"})
        else:
            self._send_json(404, {"error": "Not found"})

    def do_GET(self):
        if self.path == "/logs":
            self._send_json(200, {"count": len(LOGS), "logs": LOGS})
        else:
            self._send_json(404, {"error": "Not found"})

if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", 8004), AuditHandler)
    print("Member 4: Audit Log Service running on http://localhost:8004")
    server.serve_forever()
