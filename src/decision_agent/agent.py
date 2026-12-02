"""Multi-step workflow agent with schema reasoning, HITL checkpoints, and audit logging."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from .schema_guard import SchemaGuard, SchemaValidationError
from .store import AuditTraceStore, EnterpriseDatabase


@dataclass
class WorkflowSession:
    """Tracks multi-step workflow state across planning, HITL pause, and execution."""

    session_id: str
    query_text: str
    status: str = "running"
    plan_steps: list[str] = field(default_factory=list)
    proposed_sql: str | None = None
    hitl_prompt: str | None = None
    human_approved: bool | None = None
    rows: list[dict[str, Any]] = field(default_factory=list)
    recommendation: str | None = None
    error: str | None = None


class DecisionSupportAgent:
    """Executes multi-step SQL reasoning and tool orchestration with HITL checkpoints."""

    def __init__(
        self,
        db: EnterpriseDatabase | None = None,
        traces: AuditTraceStore | None = None,
    ) -> None:
        self.db = db or EnterpriseDatabase()
        self.traces = traces or AuditTraceStore()
        self.schema = self.db.get_schema()
        self.guard = SchemaGuard(self.schema)
        self.sessions: dict[str, WorkflowSession] = {}

    def start_workflow(self, query_text: str, session_id: str | None = None) -> WorkflowSession:
        """Reason over schema, plan SQL, and either pause for HITL or execute safely."""
        sid = session_id or f"wf_{uuid.uuid4().hex[:8]}"
        session = WorkflowSession(session_id=sid, query_text=query_text)
        self.sessions[sid] = session

        self.traces.record(sid, "workflow_started", {"query_text": query_text})
        session.plan_steps = self._build_plan(query_text)
        self.traces.record(sid, "schema_reasoned", {"plan_steps": session.plan_steps, "tables": sorted(self.schema)})

        sql, hitl_reason = self._synthesize_sql(query_text)
        session.proposed_sql = sql

        try:
            referenced_tables = self.guard.validate(sql)
            self.traces.record(sid, "schema_verified", {"sql": sql, "tables": referenced_tables})
        except SchemaValidationError as exc:
            session.status = "blocked"
            session.error = f"{exc.code}: {exc.message}"
            self.traces.record(sid, "tool_execution_blocked", {"code": exc.code, "message": exc.message})
            return session

        if hitl_reason:
            session.status = "awaiting_approval"
            session.hitl_prompt = hitl_reason
            self.traces.record(sid, "hitl_checkpoint_paused", {"prompt": hitl_reason, "proposed_sql": sql})
            return session

        return self._execute_and_summarize(session)

    def approve_checkpoint(self, session_id: str, approved: bool, reviewer_note: str = "") -> WorkflowSession:
        """Resolve a paused HITL checkpoint and complete or cancel the workflow."""
        if session_id not in self.sessions:
            raise KeyError(f"Unknown workflow session: {session_id}")
        session = self.sessions[session_id]
        if session.status != "awaiting_approval":
            raise ValueError(f"Session '{session_id}' is not awaiting approval (status={session.status}).")

        session.human_approved = approved
        self.traces.record(
            session_id,
            "hitl_checkpoint_resolved",
            {"approved": approved, "reviewer_note": reviewer_note},
        )
        if not approved:
            session.status = "rejected"
            session.recommendation = f"Workflow halted by reviewer. Note: {reviewer_note or 'none'}"
            return session

        return self._execute_and_summarize(session)

    def _build_plan(self, query_text: str) -> list[str]:
        return [
            "Inspect enterprise schema for accounts, contracts, and incidents",
            f"Map business intent ('{query_text[:60]}') to schema-grounded SQL",
            "Verify read-only query safety and check for HITL escalation triggers",
            "Execute verified query and synthesize decision recommendation",
        ]

    def _synthesize_sql(self, query_text: str) -> tuple[str, str | None]:
        q = query_text.lower()
        if "drop " in q or "delete " in q or "update " in q:
            return query_text, None

        if "renewal" in q or "risk" in q or "churn" in q:
            return (
                "SELECT a.company_name, a.arr_usd, c.status, c.renewal_quarter, "
                "COUNT(i.incident_id) AS missed_sla_incidents "
                "FROM accounts a "
                "JOIN contracts c ON a.account_id = c.account_id "
                "LEFT JOIN incidents i ON a.account_id = i.account_id AND i.sla_met = 0 "
                "WHERE c.status IN ('at_risk', 'churned') "
                "GROUP BY a.company_name, a.arr_usd, c.status, c.renewal_quarter "
                "ORDER BY a.arr_usd DESC"
            ), "Confirm retention-risk escalation scope before querying SLA + contract status across Enterprise accounts."

        if "sla" in q or "incident" in q:
            return (
                "SELECT a.company_name, i.severity, i.resolved_hours "
                "FROM accounts a JOIN incidents i ON a.account_id = i.account_id "
                "WHERE i.sla_met = 0 ORDER BY i.resolved_hours DESC"
            ), None

        return (
            "SELECT a.company_name, a.segment, a.arr_usd, c.status "
            "FROM accounts a JOIN contracts c ON a.account_id = c.account_id "
            "ORDER BY a.arr_usd DESC"
        ), None

    def _execute_and_summarize(self, session: WorkflowSession) -> WorkflowSession:
        assert session.proposed_sql is not None
        rows = self.db.run_select(session.proposed_sql)
        session.rows = rows
        session.status = "completed"
        session.recommendation = self._format_recommendation(rows)
        self.traces.record(
            session.session_id,
            "workflow_completed",
            {"row_count": len(rows), "recommendation": session.recommendation},
        )
        return session

    @staticmethod
    def _format_recommendation(rows: list[dict[str, Any]]) -> str:
        if not rows:
            return "No matching enterprise records found for the verified query."
        top = rows[0]
        return f"Returned {len(rows)} verified record(s). Top priority record: {top}"
