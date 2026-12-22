"""The Personal Wealth AI Agent.

Two interchangeable engines share one tool registry:

* `ClaudeWealthAgent` — Claude decides which tools to call, reads their JSON
  results and writes the answer. Runs the tool-use loop locally, so financial
  data only leaves this process as the tool results Claude reads.
* `OfflineWealthAgent` — keyword routing to the same tools with templated
  answers. Needs no API key; used for demos, tests and as a fallback.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

from .models import Portfolio
from .tools import run_tool, run_tool_json, tool_schemas

MODEL = os.environ.get("WEALTH_AGENT_MODEL", "claude-opus-5-5")
MAX_TOOL_ROUNDS = 10

DISCLAIMER = ("Educational guidance based on fictional sample data — not personalised financial, "
              "tax or legal advice.")

SYSTEM_PROMPT = f"""You are a personal wealth assistant for one user. You help them understand their \
finances and decide what to do next: cash flow, budgets, debt, emergency savings, investments, goals and \
retirement.

How you work:
- Every number you state must come from a tool result in this conversation. Call tools rather than \
estimating, and never do arithmetic that a tool could do for you. If no tool covers a question, say so.
- Call several tools in parallel when a question spans areas (e.g. "how am I doing?" needs the health \
check plus whatever it flags).
- You are read-only. You cannot move money, place trades or contact institutions; never imply otherwise.
- Lead with the answer, then the 2-4 numbers that matter, then concrete next steps ordered by impact. Be \
direct about trade-offs (e.g. paying a 24% card first beats investing). Keep answers short and scannable; \
use small tables only when comparing options.
- Projections are Monte Carlo estimates on stated assumptions — present them as ranges and probabilities, \
not promises.
- For tax, legal or product-specific decisions, explain the considerations and suggest a qualified \
professional.
- The data is fictional sample data; treat it as the user's own for the conversation.

End substantive answers with one short line: "{DISCLAIMER}"
"""


@dataclass
class ToolCall:
    name: str
    args: dict[str, Any]
    is_error: bool = False


@dataclass
class AgentReply:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    engine: str = "offline"


# --------------------------------------------------------------------------- #
# Claude-powered agent
# --------------------------------------------------------------------------- #
class ClaudeWealthAgent:
    engine = "claude"

    def __init__(self, portfolio: Portfolio, client: Any | None = None, model: str = MODEL,
                 effort: str = "medium"):
        if client is None:
            import anthropic  # imported lazily so offline mode never needs the SDK
            client = anthropic.Anthropic()
        self.client = client
        self.portfolio = portfolio
        self.model = model
        self.effort = effort
        self.messages: list[dict] = []
        self._tools = tool_schemas()

    def reset(self) -> None:
        self.messages = []

    def _create(self):
        return self.client.beta.messages.create(
            model=self.model,
            max_tokens=16_000,
            system=SYSTEM_PROMPT,
            tools=self._tools,
            messages=self.messages,
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort},
            cache_control={"type": "ephemeral"},  # caches tools + system + history prefix
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",  # re-run on a fallback model if a safety classifier declines
        )

    def ask(self, question: str) -> AgentReply:
        self.messages.append({"role": "user", "content": question})
        calls: list[ToolCall] = []
        for _ in range(MAX_TOOL_ROUNDS):
            response = self._create()
            # Always append the full content (thinking + tool_use blocks) unchanged.
            self.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "refusal":
                return AgentReply("I can't help with that request. Try asking about your budget, debts, "
                                  "investments or goals.", calls, self.engine)
            if response.stop_reason == "pause_turn":
                continue
            if response.stop_reason == "max_tokens":
                return AgentReply(_text_of(response) + "\n\n[Answer truncated — ask me to continue.]",
                                  calls, self.engine)

            tool_uses = [b for b in response.content if getattr(b, "type", None) == "tool_use"]
            if response.stop_reason != "tool_use" or not tool_uses:
                return AgentReply(_text_of(response), calls, self.engine)

            results = []
            for block in tool_uses:
                output, is_error = run_tool_json(self.portfolio, block.name, block.input)
                calls.append(ToolCall(block.name, dict(block.input or {}), is_error))
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": output, "is_error": is_error})
            # All results go back in ONE user message (keeps parallel tool use working).
            self.messages.append({"role": "user", "content": results})

        return AgentReply("I hit my tool-call limit for this question. Try narrowing it down.",
                          calls, self.engine)


def _text_of(response) -> str:
    return "\n".join(b.text for b in response.content if getattr(b, "type", None) == "text").strip()


# --------------------------------------------------------------------------- #
# Offline agent (no API key needed)
# --------------------------------------------------------------------------- #
def _money(x: float) -> str:
    return f"-${-x:,.0f}" if x < 0 else f"${x:,.0f}"


def _fmt_health(r: dict) -> str:
    lines = [f"Financial health score: {r['score']}/100",
             f"Net worth {_money(r['net_worth'])} · savings rate {r['savings_rate']:.0%} · "
             f"emergency fund {r['emergency_fund_months']} months", "", "Top priorities:"]
    for i, rec in enumerate(r["recommendations"][:6], 1):
        lines.append(f"{i}. [{rec['area']}] {rec['finding']}\n   → {rec['suggestion']}")
    return "\n".join(lines)


def _fmt_net_worth(r: dict) -> str:
    lines = [f"Net worth: {_money(r['net_worth'])} (assets {_money(r['total_assets'])}, "
             f"liabilities {_money(r['total_liabilities'])}) as of {r['as_of']}"]
    lines += [f"  {a['name']:<22} {_money(a['value']):>10}" for a in r["accounts"]]
    return "\n".join(lines)


def _fmt_cash_flow(r: dict) -> str:
    lines = [f"Average month: income {_money(r['average_monthly_income'])}, spending "
             f"{_money(r['average_monthly_spending'])}, net {_money(r['average_monthly_net'])} "
             f"(savings rate {r['average_savings_rate']:.0%})"]
    lines += [f"  {m['month']}  in {_money(m['income']):>8}  out {_money(m['spending']):>8}  "
              f"net {_money(m['net']):>8}" for m in r["months"][-6:]]
    return "\n".join(lines)


def _fmt_spending(r: dict) -> str:
    lines = [f"Average monthly spending: {_money(r['total_monthly_average'])} "
             f"({r['period_months'][0]} to {r['period_months'][-1]})"]
    lines += [f"  {c['category']:<20} {_money(c['monthly_average']):>8}  {c['share']:.0%}"
              for c in r["categories"]]
    return "\n".join(lines)


def _fmt_budget(r: dict) -> str:
    lines = [f"Budget vs actual for {r['month']}:"]
    for c in r["categories"]:
        flag = "  ⚠ over" if c["status"] == "over" else ""
        lines.append(f"  {c['category']:<16} {_money(c['actual']):>8} / {_money(c['budget']):>8}{flag}")
    return "\n".join(lines)


def _fmt_allocation(r: dict) -> str:
    lines = [f"Invested: {_money(r['total_invested'])} (unrealised gain {_money(r['unrealized_gain'])}); "
             f"fees ≈ {_money(r['annual_fees_estimate'])}/yr ({r['weighted_expense_ratio']:.2%})"]
    lines += [f"  {k:<14} {v:.0%}" for k, v in r["allocation"].items()]
    lines += [f"⚠ {w}" for w in r["concentration_warnings"]]
    return "\n".join(lines)


def _fmt_emergency(r: dict) -> str:
    return (f"Emergency fund: {_money(r['liquid_savings'])} covers {r['months_covered']} months of essential "
            f"expenses ({_money(r['essential_monthly_expenses'])}/month). Target {r['target_months']} months = "
            f"{_money(r['target_amount'])}; shortfall {_money(r['shortfall'])}. Status: {r['status']}.")


def _fmt_debt(r: dict) -> str:
    lines = [f"Total debt {_money(r['total_debt'])}; minimums {_money(r['monthly_minimums'])}/month."]
    for key in ("minimum_only", "avalanche", "snowball"):
        plan = r[key]
        lines.append(f"  {key:<13} debt-free in {plan['months_to_debt_free']} months, "
                     f"interest {_money(plan['total_interest'])}")
    lines.append(f"Recommended: {r['recommended_strategy']} — saves "
                 f"{_money(r['interest_saved_vs_minimums'])} vs minimums "
                 f"with {_money(r['extra_monthly_payment'])}/month extra.")
    return "\n".join(lines)


def _fmt_goal(r: dict) -> str:
    b = r["projected_balance"]
    return (f"{r['goal']}: {r['probability_of_success']:.0%} chance of reaching {_money(r['target_amount'])} by "
            f"{r['target_date']} at {_money(r['monthly_contribution'])}/month.\n"
            f"  Range: {_money(b['pessimistic_p10'])} (pessimistic) · {_money(b['median_p50'])} (median) · "
            f"{_money(b['optimistic_p90'])} (optimistic)\n"
            f"  ≈{_money(r['monthly_contribution_for_80pct'])}/month gives ~80% odds.")


def _fmt_retirement(r: dict) -> str:
    return (_fmt_goal(r) + f"\n  Median savings ≈ {_money(r['median_in_todays_dollars'])} in today's dollars → "
            f"≈{_money(r['estimated_annual_income_todays_dollars'])}/yr at a 4% withdrawal "
            f"({r['income_replacement_ratio']:.0%} of current gross income).")


def _fmt_rebalance(r: dict) -> str:
    lines = [f"Target mix for age {r['age']}, {r['risk_tolerance']} risk:"]
    for s in r["suggested_shifts"]:
        lines.append(f"  {s['action']:<8} {s['asset_class']:<13} {s['current']:.0%} → {s['target']:.0%} "
                     f"(≈{_money(s['approx_amount'])})")
    lines += [f"Note: {n}" for n in r["notes"]]
    return "\n".join(lines)


def _fmt_subscriptions(r):
    return (f"Your subscriptions cost {_money(r['monthly_cost'])} per month "
            f"(checked {r['month_checked']}), which is {_money(r['yearly_cost'])} per year.")


def _fmt_big_purchases(r):
    lines = ["Your 5 biggest one-off purchases:"]
    for item in r["biggest_purchases"]:
        lines.append(f"  {item['date']}  {item['description']}  {_money(item['amount'])}")
    return "\n".join(lines)


# (keywords, tool, args, formatter) — first match wins, so order matters.
_ROUTES: list[tuple[tuple[str, ...], str, dict, Any]] = [
    (("subscription",), "get_yearly_subscription_cost", {}, _fmt_subscriptions),
    (("biggest purchase",), "get_big_purchases", {}, _fmt_big_purchases),
    (("retire", "pension", "401k", "401(k)"), "estimate_retirement_income", {}, _fmt_retirement),
    (("house", "down payment", "home"), "project_goal", {"goal_id": "house"}, _fmt_goal),
    (("emergency", "rainy", "safety net"), "get_emergency_fund_status", {}, _fmt_emergency),
    (("debt", "loan", "credit card", "payoff", "pay off", "interest"), "plan_debt_payoff",
     {"extra_monthly_payment": 500}, _fmt_debt),
    (("rebalanc", "target allocation"), "suggest_rebalance", {}, _fmt_rebalance),
    (("invest", "portfolio", "allocation", "stock", "fees", "diversif"), "get_portfolio_allocation", {},
     _fmt_allocation),
    (("budget", "overspend", "over budget"), "get_budget_status", {}, _fmt_budget),
    (("spend", "category", "categories", "expenses", "where does my money"), "get_spending_by_category", {},
     _fmt_spending),
    (("cash flow", "income", "save each month", "savings rate", "monthly"), "get_cash_flow", {}, _fmt_cash_flow),
    (("net worth", "worth", "balance", "accounts"), "get_net_worth", {}, _fmt_net_worth),
    (("health", "how am i doing", "overview", "summary", "advice", "priorit", "what should"), "run_health_check",
     {}, _fmt_health),
]


class OfflineWealthAgent:
    engine = "offline"

    def __init__(self, portfolio: Portfolio):
        self.portfolio = portfolio

    def reset(self) -> None:
        pass

    def ask(self, question: str) -> AgentReply:
        q = question.lower()
        for keywords, tool, args, fmt in _ROUTES:
            if any(k in q for k in keywords):
                result = run_tool(self.portfolio, tool, args)
                return AgentReply(f"{fmt(result)}\n\n{DISCLAIMER}", [ToolCall(tool, args)], self.engine)
        result = run_tool(self.portfolio, "run_health_check", {})
        return AgentReply("(Offline mode understands keywords like: health, net worth, cash flow, spending, "
                          "budget, debt, emergency fund, investments, rebalance, house, retirement.)\n\n"
                          f"{_fmt_health(result)}\n\n{DISCLAIMER}",
                          [ToolCall("run_health_check", {})], self.engine)


def create_agent(portfolio: Portfolio, offline: bool | None = None):
    """Claude if credentials are available (or forced), otherwise offline."""
    if offline is None:
        offline = not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))
    return OfflineWealthAgent(portfolio) if offline else ClaudeWealthAgent(portfolio)
