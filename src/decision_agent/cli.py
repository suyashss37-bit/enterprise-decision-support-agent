"""CLI entrypoint for interactive demo or starting the enterprise REST API server."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict

from .agent import DecisionSupportAgent
from .api import create_app_server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="enterprise-agent")
    sub = parser.add_subparsers(dest="command", required=True)

    demo_p = sub.add_parser("demo", help="Run a sample enterprise decision-support workflow")
    demo_p.add_argument("--query", default="Identify at-risk enterprise accounts before renewal")

    serve_p = sub.add_parser("serve", help="Start the REST backend API server")
    serve_p.add_argument("--host", default="127.0.0.1")
    serve_p.add_argument("--port", type=int, default=8080)

    args = parser.parse_args(argv)
    agent = DecisionSupportAgent()

    if args.command == "demo":
        session = agent.start_workflow(args.query)
        if session.status == "awaiting_approval":
            session = agent.approve_checkpoint(session.session_id, approved=True, reviewer_note="Approved via CLI demo")
        print(json.dumps(asdict(session), indent=2))
        return 0

    if args.command == "serve":
        server = create_app_server(agent, host=args.host, port=args.port)
        print(f"Serving Enterprise Decision-Support Agent API on http://{args.host}:{args.port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            server.shutdown()
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
