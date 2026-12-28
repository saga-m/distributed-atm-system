import json
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib import request, error

ORCHESTRATOR_URL = "http://localhost:8002"
ACCOUNT_SERVICE_URL = "http://localhost:8001"

def send_withdraw(idx, acc_id="ACC-101", amount=250.0, idem_key=None):
    trace_id = f"test-race-{idx}-{uuid.uuid4().hex[:6]}"
    if idem_key is None:
        idem_key = f"idem-race-{idx}-{uuid.uuid4().hex[:6]}"
    req = request.Request(
        url=f"{ORCHESTRATOR_URL}/transactions/withdraw",
        data=json.dumps({"account_id": acc_id, "amount": amount}).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Trace-ID": trace_id, "Idempotency-Key": idem_key},
        method="POST"
    )
    try:
        with request.urlopen(req, timeout=5.0) as resp:
            return idx, trace_id, resp.status, resp.read().decode("utf-8")
    except error.HTTPError as e:
        return idx, trace_id, e.code, e.read().decode("utf-8")
    except Exception as e:
        return idx, trace_id, "ERROR", str(e)

def test_concurrent_withdrawals():
    print("\n=== TEST 1: Concurrent Withdrawals (Race Condition Check) ===")
    print("Sending 6 concurrent withdrawals of 250.0 from ACC-101 (Initial 1000.0)...")
    with ThreadPoolExecutor(max_workers=6) as ex:
        futures = [ex.submit(send_withdraw, i) for i in range(1, 7)]
        for f in as_completed(futures):
            print("Result:", f.result())

def test_idempotency():
    print("\n=== TEST 2: Idempotency Check (Duplicate Request) ===")
    fixed_key = f"idem-dup-{uuid.uuid4().hex[:6]}"
    print(f"Sending same withdrawal twice with Idempotency-Key={fixed_key}")
    print("Call 1:", send_withdraw(1, "ACC-102", 50.0, fixed_key))
    print("Call 2:", send_withdraw(2, "ACC-102", 50.0, fixed_key))

if __name__ == "__main__":
    test_concurrent_withdrawals()
    test_idempotency()
