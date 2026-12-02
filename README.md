# Enterprise Decision-Support Agent

An applied agentic AI system built in Python for **multi-step SQL querying, schema reasoning, human-in-the-loop (HITL) checkpoints, and auditable backend REST execution** over structured proprietary datasets.

Built by [Suyash Shinde](https://github.com/suyashss37-bit).

---

## Architecture

- **`schema_guard.py` (`SchemaGuard`):** Performs schema-grounded pre-execution SQL verification (read-only `SELECT`/`WITH` checks, table allowlists, and alias-resolved column validation) to prevent invalid tool executions.
- **`agent.py` (`DecisionSupportAgent`):** Plans multi-step queries over `accounts`, `contracts`, and `incidents`, pauses high-risk/retention queries at HITL approval checkpoints, and synthesizes grounded recommendations.
- **`store.py` (`EnterpriseDatabase`, `AuditTraceStore`):** Hosts structured relational data and emits timestamped JSON audit trails per `session_id`.
- **`api.py` (`create_app_server`):** Exposes production-style REST endpoints (`GET /health`, `POST /workflows/query`, `POST /workflows/approve`, `GET /traces/{session_id}`).

## Quickstart

```bash
# Run CLI demo workflow (includes HITL checkpoint approval)
PYTHONPATH=src python -m decision_agent.cli demo

# Start REST backend server
PYTHONPATH=src python -m decision_agent.cli serve --port 8080

# Run unit & API integration tests
PYTHONPATH=src python -m unittest discover -s tests -v
```

## License
MIT License — Copyright (c) 2026 Suyash Shinde
