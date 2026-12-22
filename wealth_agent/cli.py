"""Command-line interface.

    python -m wealth_agent                 # interactive chat
    python -m wealth_agent ask "How am I doing?"
    python -m wealth_agent report          # full offline financial report
    python -m wealth_agent generate-data   # (re)write data/sample_portfolio.json
    python -m wealth_agent tools           # list the agent's tools

Add --offline to force the no-API-key engine, or --claude to require Claude.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .agent import DISCLAIMER, AgentReply, OfflineWealthAgent, create_agent
from .sample_data import DEFAULT_DATA_PATH, build_portfolio, load_portfolio, save_portfolio
from .tools import TOOLS

REPORT_QUESTIONS = ["health check", "net worth", "cash flow", "budget", "debt payoff",
                    "emergency fund", "investments", "rebalance", "house down payment", "retirement"]


def _print_reply(reply: AgentReply, show_tools: bool) -> None:
    if show_tools and reply.tool_calls:
        used = ", ".join(f"{c.name}{'(error)' if c.is_error else ''}" for c in reply.tool_calls)
        print(f"  [{reply.engine} · tools: {used}]")
    print(reply.text)


def _make_agent(args):
    portfolio = load_portfolio(Path(args.data))
    offline = True if args.offline else (False if args.claude else None)
    return create_agent(portfolio, offline=offline)


def _chat(agent, show_tools: bool) -> int:
    mode = "Claude" if agent.engine == "claude" else "offline (no API key detected)"
    print(f"Personal Wealth Agent — {mode} mode. Data: {agent.portfolio.profile.name}, "
          f"as of {agent.portfolio.as_of}.")
    print("Ask anything about your finances. Commands: /reset, /quit\n")
    while True:
        try:
            q = input("you › ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not q:
            continue
        if q in ("/quit", "/exit"):
            return 0
        if q == "/reset":
            agent.reset()
            print("Conversation cleared.\n")
            continue
        try:
            _print_reply(agent.ask(q), show_tools)
        except Exception as e:  # keep the REPL alive on API/network errors
            print(f"[error] {type(e).__name__}: {e}")
        print()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wealth_agent", description="Personal Wealth AI Agent")
    parser.add_argument("command", nargs="?", default="chat",
                        choices=["chat", "ask", "report", "generate-data", "tools"])
    parser.add_argument("question", nargs="*", help="Question for the 'ask' command")
    parser.add_argument("--data", default=str(DEFAULT_DATA_PATH), help="Path to portfolio JSON")
    engine = parser.add_mutually_exclusive_group()
    engine.add_argument("--offline", action="store_true", help="Use the offline engine (no API calls)")
    engine.add_argument("--claude", action="store_true", help="Require the Claude engine")
    parser.add_argument("--show-tools", action="store_true", help="Print which tools were called")
    parser.add_argument("--seed", type=int, default=42, help="Seed for generate-data")
    args = parser.parse_args(argv)

    if args.command == "generate-data":
        path = save_portfolio(build_portfolio(args.seed), Path(args.data))
        print(f"Wrote fictional sample data to {path}")
        return 0
    if args.command == "tools":
        for t in TOOLS:
            print(f"- {t.name}: {t.description}")
        return 0
    if args.command == "report":
        agent = OfflineWealthAgent(load_portfolio(Path(args.data)))
        for q in REPORT_QUESTIONS:
            print(f"\n=== {q.title()} ===")
            print(agent.ask(q).text.replace(f"\n\n{DISCLAIMER}", ""))
        print(f"\n{DISCLAIMER}")
        return 0

    agent = _make_agent(args)
    if args.command == "ask":
        if not args.question:
            parser.error("ask needs a question, e.g. ask \"How am I doing?\"")
        _print_reply(agent.ask(" ".join(args.question)), args.show_tools)
        return 0
    return _chat(agent, args.show_tools)


if __name__ == "__main__":
    sys.exit(main())
