"""Structured proprietary SQL store and immutable audit trace logger."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class AuditEvent:
    """Structured trace event emitted for every agent decision and SQL execution."""

    session_id: str
    event_type: str
    payload: dict[str, Any]
    timestamp_utc: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )


class AuditTraceStore:
    """In-memory and JSON-exportable audit trail for enterprise compliance."""

    def __init__(self) -> None:
        self._events: list[AuditEvent] = []

    def record(self, session_id: str, event_type: str, payload: dict[str, Any]) -> AuditEvent:
        event = AuditEvent(session_id=session_id, event_type=event_type, payload=payload)
        self._events.append(event)
        return event

    def for_session(self, session_id: str) -> list[dict[str, Any]]:
        return [asdict(e) for e in self._events if e.session_id == session_id]

    def export_json(self) -> str:
        return json.dumps([asdict(e) for e in self._events], indent=2)


class EnterpriseDatabase:
    """Proprietary relational dataset seeded for enterprise decision-support workflows."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._seed()

    def _seed(self) -> None:
        existing = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='accounts'"
        ).fetchone()
        if existing:
            return
        self.conn.executescript(
            """
            CREATE TABLE accounts (
                account_id INTEGER PRIMARY KEY,
                company_name TEXT NOT NULL,
                segment TEXT NOT NULL,
                region TEXT NOT NULL,
                arr_usd REAL NOT NULL
            );

            CREATE TABLE contracts (
                contract_id INTEGER PRIMARY KEY,
                account_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                renewal_quarter TEXT NOT NULL,
                value_usd REAL NOT NULL,
                FOREIGN KEY (account_id) REFERENCES accounts(account_id)
            );

            CREATE TABLE incidents (
                incident_id INTEGER PRIMARY KEY,
                account_id INTEGER NOT NULL,
                severity TEXT NOT NULL,
                sla_met INTEGER NOT NULL,
                resolved_hours REAL NOT NULL,
                FOREIGN KEY (account_id) REFERENCES accounts(account_id)
            );

            INSERT INTO accounts VALUES
                (1, 'Apex Logistics', 'Enterprise', 'NA', 240000.0),
                (2, 'Kinetix Cloud', 'Enterprise', 'EU', 185000.0),
                (3, 'Vanguard FinTech', 'Mid-Market', 'NA', 92000.0),
                (4, 'Orion Bio', 'Enterprise', 'APAC', 310000.0);

            INSERT INTO contracts VALUES
                (10, 1, 'active', '2026-Q3', 240000.0),
                (11, 2, 'at_risk', '2026-Q2', 185000.0),
                (12, 3, 'active', '2026-Q4', 92000.0),
                (13, 4, 'churned', '2026-Q2', 310000.0);

            INSERT INTO incidents VALUES
                (100, 1, 'SEV1', 1, 1.5),
                (101, 2, 'SEV1', 0, 9.2),
                (102, 2, 'SEV2', 0, 14.0),
                (103, 4, 'SEV1', 0, 11.4);
            """
        )

    def get_schema(self) -> dict[str, list[str]]:
        tables = [
            r["name"]
            for r in self.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        ]
        schema: dict[str, list[str]] = {}
        for table in tables:
            cols = [r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})").fetchall()]
            schema[table] = cols
        return schema

    def run_select(self, query: str, max_rows: int = 50) -> list[dict[str, Any]]:
        cursor = self.conn.execute(query)
        return [dict(row) for row in cursor.fetchmany(max_rows)]
