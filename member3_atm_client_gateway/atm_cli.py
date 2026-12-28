import json
import uuid
from urllib import request, error

ORCHESTRATOR_URL = "http://localhost:8002"
ACCOUNT_SERVICE_URL = "http://localhost:8001"

def call_api(url, method="GET", payload=None, idem_key=None):
    trace_id = f"atm-{uuid.uuid4().hex[:8]}"
    headers = {"Content-Type": "application/json", "X-Trace-ID": trace_id}
    if idem_key:
        headers["Idempotency-Key"] = idem_key
    data = json.dumps(payload).encode("utf-8") if payload else None
    req = request.Request(url=url, data=data, headers=headers, method=method)
    try:
        with request.urlopen(req, timeout=5.0) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8")), trace_id
    except error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8")), trace_id
    except Exception as e:
        return 503, {"error": str(e)}, trace_id

def main():
    print("=== Distributed ATM Terminal ===")
    while True:
        print("\n1. Check Balance")
        print("2. Withdraw")
        print("3. Deposit")
        print("4. Transfer")
        print("5. Exit")
        choice = input("Select option: ").strip()

        if choice == "1":
            acc = input("Account ID (e.g. ACC-101): ").strip()
            status, res, tid = call_api(f"{ACCOUNT_SERVICE_URL}/accounts/{acc}")
            print(f"[Trace: {tid}] Status: {status} | Response: {res}")
        elif choice == "2":
            acc = input("Account ID: ").strip()
            amt = float(input("Amount: ").strip())
            idem = f"idem-{uuid.uuid4().hex[:6]}"
            status, res, tid = call_api(f"{ORCHESTRATOR_URL}/transactions/withdraw", "POST", {"account_id": acc, "amount": amt}, idem)
            print(f"[Trace: {tid}] Status: {status} | Response: {res}")
        elif choice == "3":
            acc = input("Account ID: ").strip()
            amt = float(input("Amount: ").strip())
            idem = f"idem-{uuid.uuid4().hex[:6]}"
            status, res, tid = call_api(f"{ORCHESTRATOR_URL}/transactions/deposit", "POST", {"account_id": acc, "amount": amt}, idem)
            print(f"[Trace: {tid}] Status: {status} | Response: {res}")
        elif choice == "4":
            f_acc = input("From Account ID: ").strip()
            t_acc = input("To Account ID: ").strip()
            amt = float(input("Amount: ").strip())
            idem = f"idem-{uuid.uuid4().hex[:6]}"
            status, res, tid = call_api(f"{ORCHESTRATOR_URL}/transactions/transfer", "POST", {"from_account": f_acc, "to_account": t_acc, "amount": amt}, idem)
            print(f"[Trace: {tid}] Status: {status} | Response: {res}")
        elif choice == "5":
            break
        else:
            print("Invalid option.")

if __name__ == "__main__":
    main()
