"""Unit and integration tests for Enterprise Decision-Support Agent."""

import http.client
import json
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from decision_agent.agent import DecisionSupportAgent
from decision_agent.api import create_app_server
from decision_agent.schema_guard import SchemaGuard, SchemaValidationError


class TestDecisionAgent(unittest.TestCase):
    def test_schema_guard_blocks_unknown_columns_and_mutations(self) -> None:
        guard = SchemaGuard({"accounts": ["account_id", "company_name", "arr_usd"]})
        with self.assertRaises(SchemaValidationError) as ctx_col:
            guard.validate("SELECT a.nonexistent_col FROM accounts a")
        self.assertEqual(ctx_col.exception.code, "UNKNOWN_COLUMN")

        with self.assertRaises(SchemaValidationError) as ctx_mut:
            guard.validate("DELETE FROM accounts")
        self.assertEqual(ctx_mut.exception.code, "NON_READONLY")

    def test_hitl_checkpoint_workflow_and_audit_traces(self) -> None:
        agent = DecisionSupportAgent()
        paused = agent.start_workflow("Identify at-risk enterprise accounts before renewal")
        self.assertEqual(paused.status, "awaiting_approval")
        self.assertIsNotNone(paused.hitl_prompt)

        completed = agent.approve_checkpoint(paused.session_id, approved=True, reviewer_note="Proceed")
        self.assertEqual(completed.status, "completed")
        self.assertTrue(len(completed.rows) >= 1)

        events = agent.traces.for_session(paused.session_id)
        event_types = [e["event_type"] for e in events]
        self.assertIn("hitl_checkpoint_paused", event_types)
        self.assertIn("workflow_completed", event_types)

    def test_rest_api_endpoints(self) -> None:
        server = create_app_server(port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/health")
            health = json.loads(conn.getresponse().read().decode("utf-8"))
            self.assertEqual(health["status"], "ok")

            conn.request(
                "POST",
                "/workflows/query",
                body=json.dumps({"query": "List accounts with SLA breaches"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            result = json.loads(conn.getresponse().read().decode("utf-8"))
            conn.close()
            self.assertEqual(result["status"], "completed")
            self.assertTrue(len(result["rows"]) >= 1)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
