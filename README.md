# Distributed ATM Banking System (HTTP/REST)

A distributed banking simulation built for the **Distributed Systems Course** by a **4-member team**. It models multiple ATM client nodes communicating with **Primary & Replica Bank Servers** over **HTTP/REST (JSON)** to demonstrate core distributed systems guarantees:

- **Concurrency Control:** Account-level locking to prevent double spending and race conditions.
- **Atomic Transfers & Rollback:** Ensuring sender debit and receiver credit succeed together or roll back cleanly.
- **Idempotency:** Preventing duplicate deductions on network retries using `Idempotency-Key`.
- **Replication & Failover:** Syncing balances and transaction ledger from Primary to Replica, with `/health` heartbeats and automatic failover.
- **Distributed Tracing & Audit Logging:** Tracking every request end-to-end with `X-Trace-ID`.

---

## Architecture (Target Design — HTTP/REST)

```mermaid
flowchart LR
    ATM1[ATM Client 1 CLI] -->|HTTP/REST JSON| Primary[Primary Bank Server :8001]
    ATM2[ATM Client 2 CLI] -->|HTTP/REST JSON| Primary
    ATM1 -.->|Failover if :8001 down| Replica[Replica Bank Server :8002]
    ATM2 -.->|Failover if :8001 down| Replica
    Primary -->|POST /internal/replicate| Replica
    Replica -->|GET /health Heartbeat| Primary
    Monitor[Health Monitor & Test Runner] -->|GET /health & Trace Logs| Primary
    Monitor -->|GET /health| Replica
```

### Node Responsibilities & Ports

| Component | Port | Responsibility |
| :--- | :---: | :--- |
| **Primary Bank Server** | `8001` | Handles writes (`withdraw`, `deposit`, `transfer`), account-level locks, `Idempotency-Key` checks, and ledger updates. |
| **Replica Bank Server** | `8002` | Receives replicated updates via `/internal/replicate`, checks `/health` heartbeat, and takes over on Primary failure. |
| **ATM Client Nodes (CLI)** | Client | Simulates `ATM-1`, `ATM-2`, etc., generates `X-Trace-ID` & `Idempotency-Key`, handles timeout/retry, and switches to Replica on failure. |
| **Health Monitor & Test Runner** | Tooling | Checks server health, aggregates trace logs by `X-Trace-ID`, and runs the 4 verification scenarios. |

---

## HTTP/REST API Contract (Target Spec)

Required headers for write requests:
- `Content-Type: application/json`
- `X-Trace-ID: <unique-trace-id>`
- `Idempotency-Key: <unique-idempotency-key>` (for withdraw, deposit, transfer)

| Method | Endpoint | Description & Expected Status Codes |
| :--- | :--- | :--- |
| `GET` | `/accounts/{id}/balance` | Returns current balance (`200 OK`) or `404 Not Found` if account does not exist. |
| `POST` | `/transactions/withdraw` | Withdraws amount with `Idempotency-Key`. Returns `200 OK`, or `409 Conflict` for insufficient funds. |
| `POST` | `/transactions/deposit` | Deposits amount, updates ledger, and replicates to Replica (`200 OK`). |
| `POST` | `/transactions/transfer` | Atomic transfer between two accounts with rollback if receiver credit fails. |
| `POST` | `/internal/replicate` | Internal endpoint from Primary to Replica to sync balances and ledger updates. |
| `GET` | `/health` | Heartbeat check returning `200 OK` with server role (`PRIMARY` / `REPLICA`). |

> Standard error status for unreachable server / failover trigger: `503 Service Unavailable`.

---

## Team Division (4 Members)

| Member | Role | Core Deliverables | Git Branch |
| :--- | :--- | :--- | :--- |
| **Member 1** | **Core Banking & Locking** | REST endpoints (balance, withdraw, deposit, transfer), account-level locks against race conditions, atomic transfer & rollback logic. | `member1-core-locking` |
| **Member 2** | **Replication & Failover** | Replica server (`:8002`), `/internal/replicate` sync for balances & ledger, `/health` heartbeat check & automatic failover promotion. | `member2-replication-failover` |
| **Member 3** | **Idempotency & ATM Client** | `Idempotency-Key` storage/retrieval against double charging, ATM CLI with timeout & retry, automatic routing to Replica when Primary fails. | `member3-idempotency-atm` |
| **Member 4** | **Testing, Tracing & Demo** | `X-Trace-ID` propagation & Audit Log formatting, concurrent & fault test scripts, final technical report & live demo preparation. | `member4-testing-tracing` |

---

## Current Repository Status (Important Note for the Team)

This initial commit contains the **earlier prototype starter code** (`member1_core_account_service`, `member2_transaction_orchestrator`, `member3_atm_client_gateway`, `member4_audit_testing_suite`) alongside the updated **HTTP/REST Full Report** in `docs/Distributed_ATM_HTTP_REST_Report.pdf`.

> **Difference to align on next:** The starter Python files use an Orchestrator/Microservices layout (`8001` Account Service, `8002` Transaction Orchestrator, `8004` Audit Service) and **do not yet implement** the updated target architecture (`Primary :8001` + `Replica :8002` + `/internal/replicate` + `/health` + automatic failover). Each member should update/refactor their assigned module on their own branch to match the API Contract above.

### Running the Current Starter Prototype (Zero External Dependencies)
Open 4 separate terminals from inside the project root:
1. **Terminal 1:** `python member1_core_account_service/account_service.py` (Port `8001`)
2. **Terminal 2:** `python member4_audit_testing_suite/audit_service.py` (Port `8004`)
3. **Terminal 3:** `python member2_transaction_orchestrator/transaction_service.py` (Port `8002`)
4. **Terminal 4:** `python member3_atm_client_gateway/atm_cli.py`

Run current starter test script:
```bash
python member4_audit_testing_suite/test_suite.py
```

---

## Implementation Phases

1. **Phase 1 — API Contracts:** Finalize JSON schemas, field names, status codes, `X-Trace-ID`, and `Idempotency-Key` headers.
2. **Phase 2 — Core Development:** Build each member's component independently (FastAPI / Flask / stdlib HTTP + SQLite or JSON File Ledger).
3. **Phase 3 — Integration & Fault Tolerance:** Connect Primary ↔ Replica ↔ ATM Clients and enable Retry, Timeout, and Failover.
4. **Phase 4 — Testing & Demo:** Execute all 4 test scenarios and capture trace logs for the discussion/presentation.

---

## Test Scenarios (Target Verification for Discussion)

1. **Concurrent Withdrawal Race:** Account balance = `1000`. Send **10 concurrent** withdrawals of `800` via `POST /transactions/withdraw`. Expected: **1 succeeds (`200`)**, **9 rejected (`409 Conflict`)**, balance never goes negative.
2. **Idempotency Test:** Send the same withdrawal request twice with the same `Idempotency-Key`. Expected: same response returned without deducting twice.
3. **Failover Test:** Stop Primary (`8001`) while running and send a balance check or withdrawal from ATM CLI. Expected: request routes automatically to Replica (`8002`) with up-to-date balances.
4. **Atomic Transfer Rollback:** Simulate a failure while crediting the receiver during `POST /transactions/transfer`. Expected: sender's balance is rolled back automatically with no lost funds.

---

## Git Workflow for the Team

Do **not** push directly to `main`. Follow this workflow so everyone's contribution is cleanly tracked:

```bash
# 1. Clone the repository
git clone https://github.com/<YOUR_USERNAME>/<REPO_NAME>.git
cd <REPO_NAME>

# 2. Create your assigned branch
git checkout -b member1-core-locking   # replace with your branch name

# 3. Make your changes, commit, and push
git add .
git commit -m "Implement account-level locking and transfer rollback"
git push -u origin member1-core-locking
```

Then open a **Pull Request** on GitHub into `main` for review before merging.

---

## Project Documentation

- Full updated report (Arabic): `docs/Distributed_ATM_HTTP_REST_Report.pdf`
