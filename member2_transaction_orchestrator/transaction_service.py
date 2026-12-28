import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib import request, error

ACCOUNT_SERVICE_URL = "http://localhost:8001"
AUDIT_SERVICE_URL = "http://localhost:8004"

def send_audit_log(trace_id, event_type, details):
    try:
        req = request.Request(
            url=f"{AUDIT_SERVICE_URL}/logs",
            data=json.dumps({"trace_id": trace_id, "service": "TransactionOrchestrator", "event": event_type, "details": details}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Trace-ID": trace_id},
            method="POST"
        )
        request.urlopen(req, timeout=1.5)
    except Exception:
        pass # Non-blocking audit logging

def call_account_service(endpoint, payload, trace_id, idem_key, retries=2):
    url = f"{ACCOUNT_SERVICE_URL}{endpoint}"
    headers = {
        "Content-Type": "application/json",
        "X-Trace-ID": trace_id,
    }
    if idem_key:
        headers["Idempotency-Key"] = idem_key

    for attempt in range(1, retries + 2):
        try:
            req = request.Request(
                url=url,
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST"
            )
            with request.urlopen(req, timeout=3.0) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))
        except Exception as e:
            print(f"[{trace_id}] Retry {attempt} failed for {endpoint}: {e}")
            time.sleep(0.3)
    return 503, {"error": "Account Service unavailable after retries"}

class TransactionHandler(BaseHTTPRequestHandler):
    def _send_json(self, status, data):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode("utf-8"))

    def do_POST(self):
        trace_id = self.headers.get("X-Trace-ID", "no-trace")
        idem_key = self.headers.get("Idempotency-Key")
        content_len = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(content_len)) if content_len > 0 else {}

        if self.path == "/transactions/withdraw":
            acc_id = body.get("account_id")
            amount = body.get("amount")
            print(f"[{trace_id}] Orchestrator: Withdraw {amount} from {acc_id}")
            status, res = call_account_service("/accounts/withdraw", {"account_id": acc_id, "amount": amount}, trace_id, idem_key)
            send_audit_log(trace_id, "WITHDRAW", {"account_id": acc_id, "amount": amount, "status": status})
            return self._send_json(status, res)

        elif self.path == "/transactions/deposit":
            acc_id = body.get("account_id")
            amount = body.get("amount")
            print(f"[{trace_id}] Orchestrator: Deposit {amount} to {acc_id}")
            status, res = call_account_service("/accounts/deposit", {"account_id": acc_id, "amount": amount}, trace_id, idem_key)
            send_audit_log(trace_id, "DEPOSIT", {"account_id": acc_id, "amount": amount, "status": status})
            return self._send_json(status, res)

        elif self.path == "/transactions/transfer":
            from_acc = body.get("from_account")
            to_acc = body.get("to_account")
            amount = body.get("amount")
            print(f"[{trace_id}] Orchestrator: Transfer {amount} from {from_acc} -> {to_acc}")

            # Step 1: Withdraw from sender
            w_status, w_res = call_account_service(
                "/accounts/withdraw",
                {"account_id": from_acc, "amount": amount},
                trace_id,
                f"{idem_key}-w" if idem_key else None
            )
            if w_status != 200:
                send_audit_log(trace_id, "TRANSFER_FAILED_WITHDRAW", w_res)
                return self._send_json(w_status, {"step": "withdraw", "error": w_res})

            # Step 2: Deposit to receiver
            d_status, d_res = call_account_service(
                "/accounts/deposit",
                {"account_id": to_acc, "amount": amount},
                trace_id,
                f"{idem_key}-d" if idem_key else None
            )
            if d_status != 200:
                # Compensating Action: Refund sender!
                print(f"[{trace_id}] Orchestrator: Deposit failed! Running COMPENSATING REFUND to {from_acc}")
                call_account_service(
                    "/accounts/deposit",
                    {"account_id": from_acc, "amount": amount},
                    trace_id,
                    f"{idem_key}-refund" if idem_key else None
                )
                send_audit_log(trace_id, "TRANSFER_COMPENSATED", {"from": from_acc, "to": to_acc, "amount": amount})
                return self._send_json(500, {"error": "Transfer failed at deposit step; sender refunded."})

            send_audit_log(trace_id, "TRANSFER_SUCCESS", {"from": from_acc, "to": to_acc, "amount": amount})
            return self._send_json(200, {"status": "TRANSFER_COMPLETED", "from": w_res, "to": d_res})

        else:
            self._send_json(404, {"error": "Not found"})

if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", 8002), TransactionHandler)
    print("Member 2: Transaction Orchestrator running on http://localhost:8002")
    server.serve_forever()
