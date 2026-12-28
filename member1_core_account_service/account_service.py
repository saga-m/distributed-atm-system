import json
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

DB_PATH = "accounts.db"
DB_LOCK = threading.Lock()

def init_db():
    with DB_LOCK:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS accounts (
                account_id TEXT PRIMARY KEY,
                owner_name TEXT,
                balance REAL NOT NULL,
                version INTEGER NOT NULL DEFAULT 1
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS idempotency_keys (
                idem_key TEXT PRIMARY KEY,
                response_json TEXT NOT NULL
            )
        """)
        # Seed sample accounts
        c.execute("INSERT OR IGNORE INTO accounts (account_id, owner_name, balance, version) VALUES ('ACC-101', 'Farrah', 1000.0, 1)")
        c.execute("INSERT OR IGNORE INTO accounts (account_id, owner_name, balance, version) VALUES ('ACC-102', 'Ahmed', 500.0, 1)")
        conn.commit()
        conn.close()

class AccountHandler(BaseHTTPRequestHandler):
    def _send_json(self, status, data):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode("utf-8"))

    def do_GET(self):
        parsed = urlparse(self.path)
        trace_id = self.headers.get("X-Trace-ID", "no-trace")
        if parsed.path.startswith("/accounts/"):
            acc_id = parsed.path.split("/")[-1]
            print(f"[{trace_id}] AccountService GET /accounts/{acc_id}")
            with DB_LOCK:
                conn = sqlite3.connect(DB_PATH)
                c = conn.cursor()
                c.execute("SELECT account_id, owner_name, balance, version FROM accounts WHERE account_id=?", (acc_id,))
                row = c.fetchone()
                conn.close()
            if row:
                self._send_json(200, {"account_id": row[0], "owner_name": row[1], "balance": row[2], "version": row[3]})
            else:
                self._send_json(404, {"error": "Account not found"})
        else:
            self._send_json(404, {"error": "Not found"})

    def do_POST(self):
        parsed = urlparse(self.path)
        trace_id = self.headers.get("X-Trace-ID", "no-trace")
        idem_key = self.headers.get("Idempotency-Key")
        content_len = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(content_len)) if content_len > 0 else {}

        if parsed.path in ("/accounts/withdraw", "/accounts/deposit"):
            acc_id = body.get("account_id")
            amount = float(body.get("amount", 0))
            if amount <= 0:
                return self._send_json(400, {"error": "Amount must be positive"})

            with DB_LOCK:
                conn = sqlite3.connect(DB_PATH)
                c = conn.cursor()
                # Idempotency Check
                if idem_key:
                    c.execute("SELECT response_json FROM idempotency_keys WHERE idem_key=?", (idem_key,))
                    cached = c.fetchone()
                    if cached:
                        conn.close()
                        print(f"[{trace_id}] AccountService IDEMPOTENT HIT for key={idem_key}")
                        return self._send_json(200, json.loads(cached[0]))

                c.execute("SELECT balance, version FROM accounts WHERE account_id=?", (acc_id,))
                row = c.fetchone()
                if not row:
                    conn.close()
                    return self._send_json(404, {"error": "Account not found"})

                balance, version = row
                if parsed.path == "/accounts/withdraw":
                    if balance < amount:
                        conn.close()
                        res = {"status": "FAILED", "reason": "Insufficient funds", "balance": balance}
                        print(f"[{trace_id}] AccountService WITHDRAW FAILED: Insufficient funds ({balance} < {amount})")
                        return self._send_json(409, res)
                    new_balance = balance - amount
                else:
                    new_balance = balance + amount

                c.execute("UPDATE accounts SET balance=?, version=version+1 WHERE account_id=? AND version=?",
                          (new_balance, acc_id, version))
                if c.rowcount == 0:
                    conn.close()
                    return self._send_json(409, {"error": "Concurrency conflict, please retry"})

                res = {
                    "status": "SUCCESS",
                    "account_id": acc_id,
                    "new_balance": new_balance,
                    "version": version + 1,
                    "trace_id": trace_id
                }
                if idem_key:
                    c.execute("INSERT INTO idempotency_keys (idem_key, response_json) VALUES (?, ?)",
                              (idem_key, json.dumps(res)))
                conn.commit()
                conn.close()
                print(f"[{trace_id}] AccountService {parsed.path} OK: {acc_id} new_balance={new_balance}")
                return self._send_json(200, res)
        else:
            self._send_json(404, {"error": "Not found"})

if __name__ == "__main__":
    init_db()
    server = ThreadingHTTPServer(("0.0.0.0", 8001), AccountHandler)
    print("Member 1: Core Account Service running on http://localhost:8001")
    server.serve_forever()
