import json
from types import SimpleNamespace as NS

import pytest

from wealth_agent.agent import DISCLAIMER, ClaudeWealthAgent, OfflineWealthAgent, create_agent
from wealth_agent.cli import main
from wealth_agent.sample_data import build_portfolio
from wealth_agent.tools import TOOLS, ToolError, run_tool, run_tool_json, tool_schemas


@pytest.fixture(scope="module")
def p():
    return build_portfolio()


# --------------------------------------------------------------------------- tools
def test_tool_schemas_are_valid_shape():
    names = set()
    for s in tool_schemas():
        assert set(s) == {"name", "description", "input_schema"}
        assert s["input_schema"]["type"] == "object"
        assert s["input_schema"].get("additionalProperties") is False
        names.add(s["name"])
    assert len(names) == len(TOOLS)


@pytest.mark.parametrize("tool", [t.name for t in TOOLS if t.name != "project_goal"])
def test_every_tool_runs_with_defaults(p, tool):
    out, is_error = run_tool_json(p, tool, {})
    assert not is_error
    json.loads(out)


def test_tool_argument_validation(p):
    with pytest.raises(ToolError):
        run_tool(p, "get_cash_flow", {"months": 999})
    with pytest.raises(ToolError):
        run_tool(p, "get_net_worth", {"unexpected": 1})
    with pytest.raises(ToolError):
        run_tool(p, "nope", {})
    out, is_error = run_tool_json(p, "project_goal", {"goal_id": "yacht"})
    assert is_error and "Valid ids" in out


# --------------------------------------------------------------------------- offline agent
@pytest.mark.parametrize("question,tool", [
    ("How am I doing overall?", "run_health_check"),
    ("what's my net worth", "get_net_worth"),
    ("Help me pay off my credit card", "plan_debt_payoff"),
    ("Is my emergency fund big enough?", "get_emergency_fund_status"),
    ("Will I be able to retire at 60?", "estimate_retirement_income"),
    ("Am I over budget?", "get_budget_status"),
    ("Should I rebalance?", "suggest_rebalance"),
])
def test_offline_routing(p, question, tool):
    reply = OfflineWealthAgent(p).ask(question)
    assert reply.tool_calls[0].name == tool
    assert DISCLAIMER in reply.text


def test_create_agent_without_key_is_offline(p, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    assert create_agent(p).engine == "offline"


# --------------------------------------------------------------------------- Claude agent (fake client)
class FakeMessages:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def create(self, **kwargs):
        # snapshot the message list, since the agent keeps appending to it
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        return self.responses.pop(0)


def fake_client(*responses):
    msgs = FakeMessages(responses)
    return NS(beta=NS(messages=msgs)), msgs


def tool_use(id_, name, input_):
    return NS(type="tool_use", id=id_, name=name, input=input_)


def text(t):
    return NS(type="text", text=t)


def test_claude_loop_runs_parallel_tools_and_answers(p):
    client, msgs = fake_client(
        NS(stop_reason="tool_use", content=[NS(type="thinking", thinking=""),
                                            tool_use("a", "run_health_check", {}),
                                            tool_use("b", "plan_debt_payoff", {"extra_monthly_payment": 300})]),
        NS(stop_reason="end_turn", content=[text("Pay off the Visa first.")]),
    )
    agent = ClaudeWealthAgent(p, client=client)
    reply = agent.ask("What should I do first?")

    assert reply.text == "Pay off the Visa first."
    assert [c.name for c in reply.tool_calls] == ["run_health_check", "plan_debt_payoff"]
    # Both tool results returned in a single user message, matched by id
    second = msgs.calls[1]["messages"]
    results = second[-1]["content"]
    assert second[-1]["role"] == "user" and [r["tool_use_id"] for r in results] == ["a", "b"]
    debt = json.loads(results[1]["content"])
    assert debt["extra_monthly_payment"] == 300
    # Request shape
    call = msgs.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["thinking"] == {"type": "adaptive"}
    assert call["fallbacks"] == "default"
    assert "tool_choice" not in call  # forced tool choice is rejected on this model


def test_claude_loop_reports_tool_errors_back(p):
    client, msgs = fake_client(
        NS(stop_reason="tool_use", content=[tool_use("x", "project_goal", {"goal_id": "yacht"})]),
        NS(stop_reason="end_turn", content=[text("You have no yacht goal.")]),
    )
    reply = ClaudeWealthAgent(p, client=client).ask("yacht?")
    result = msgs.calls[1]["messages"][-1]["content"][0]
    assert result["is_error"] is True
    assert reply.tool_calls[0].is_error


def test_claude_conversation_memory_and_reset(p):
    client, msgs = fake_client(NS(stop_reason="end_turn", content=[text("Hi")]),
                               NS(stop_reason="end_turn", content=[text("Again")]))
    agent = ClaudeWealthAgent(p, client=client)
    agent.ask("one")
    agent.ask("two")
    assert len(msgs.calls[1]["messages"]) == 3  # user, assistant, user
    agent.reset()
    assert agent.messages == []


def test_claude_refusal_and_truncation(p):
    client, _ = fake_client(NS(stop_reason="refusal", content=[]))
    assert "can't help" in ClaudeWealthAgent(p, client=client).ask("x").text
    client, _ = fake_client(NS(stop_reason="max_tokens", content=[text("Partial")]))
    assert "truncated" in ClaudeWealthAgent(p, client=client).ask("x").text


def test_claude_tool_round_limit(p):
    loop = [NS(stop_reason="tool_use", content=[tool_use(str(i), "get_net_worth", {})]) for i in range(20)]
    client, _ = fake_client(*loop)
    reply = ClaudeWealthAgent(p, client=client).ask("loop forever")
    assert "limit" in reply.text


# --------------------------------------------------------------------------- CLI
def test_cli_report_and_ask(capsys):
    assert main(["report"]) == 0
    out = capsys.readouterr().out
    assert "Health Check" in out and "Retirement" in out and out.count(DISCLAIMER) == 1
    assert main(["ask", "net", "worth", "--offline", "--show-tools"]) == 0
    assert "get_net_worth" in capsys.readouterr().out
