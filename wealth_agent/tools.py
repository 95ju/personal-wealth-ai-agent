"""Tool registry: the only way the agent can touch financial data.

Each tool = description + Pydantic input model + handler. The JSON schema sent
to Claude is generated from the input model, and every call is validated
against the same model before running, so the schema and the validation can
never disagree. All tools are read-only.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import analytics as A
from .models import Portfolio


class _NoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Months(_NoArgs):
    months: int = Field(default=12, ge=1, le=24, description="How many recent complete months to include.")


class _CategoryMonths(_NoArgs):
    months: int = Field(default=3, ge=1, le=12, description="Average over this many recent complete months.")


class _BudgetArgs(_NoArgs):
    month: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}$",
                              description="Month as YYYY-MM. Defaults to the most recent complete month.")


class _SearchArgs(_NoArgs):
    query: str | None = Field(default=None, description="Case-insensitive text to match in the description.")
    category: str | None = Field(default=None, description="Exact category, e.g. 'dining' or 'groceries'.")
    start_date: str | None = Field(default=None, description="Inclusive start date, YYYY-MM-DD.")
    end_date: str | None = Field(default=None, description="Inclusive end date, YYYY-MM-DD.")
    limit: int = Field(default=25, ge=1, le=100, description="Max transactions to return (most recent).")


class _DebtArgs(_NoArgs):
    extra_monthly_payment: float = Field(default=0.0, ge=0, le=100_000,
                                         description="Extra dollars per month above the minimums.")


class _GoalArgs(_NoArgs):
    goal_id: str = Field(description="Goal id, e.g. 'efund', 'house' or 'retire'. Use list_goals to discover ids.")
    monthly_contribution: float | None = Field(default=None, ge=0, le=100_000,
                                               description="What-if monthly contribution; omit to use the current plan.")


def _list_goals(p: Portfolio) -> dict:
    return {"goals": [{"id": g.id, "name": g.name, "target_amount": g.target_amount,
                       "target_date": g.target_date.isoformat(), "priority": g.priority,
                       "current_amount": round(A.goal_current_amount(p, g), 2),
                       "monthly_contribution": g.monthly_contribution} for g in p.goals]}


def _profile(p: Portfolio) -> dict:
    return {**p.profile.model_dump(mode="json"), "age": A._age(p), "as_of": p.as_of.isoformat(),
            "budget_categories": sorted(p.budgets)}


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_model: type[BaseModel]
    handler: Callable[..., dict]

    def schema(self) -> dict:
        s = self.input_model.model_json_schema()
        s.pop("title", None)
        s.setdefault("properties", {})
        return {"name": self.name, "description": self.description, "input_schema": s}


TOOLS: list[Tool] = [
    Tool("get_profile", "The user's profile: age, risk tolerance, retirement age, gross income, "
         "the data's as-of date, and the list of budget categories.", _NoArgs, _profile),
    Tool("get_net_worth", "Total assets, liabilities and net worth, with a per-account breakdown.",
         _NoArgs, A.net_worth),
    Tool("get_cash_flow", "Monthly take-home income, spending, net and savings rate for recent complete months, "
         "plus averages.", _Months, A.monthly_cash_flow),
    Tool("get_spending_by_category", "Average monthly spending per category over recent complete months, "
         "sorted largest first.", _CategoryMonths, A.spending_by_category),
    Tool("get_budget_status", "Budget vs actual for each category in one month, flagging categories over budget.",
         _BudgetArgs, A.budget_status),
    Tool("search_transactions", "Find individual transactions by text, category and/or date range. "
         "Returns the matching count, net total and the most recent matches.", _SearchArgs, A.search_transactions),
    Tool("get_yearly_subscription_cost",
         "How much the user's subscriptions (streaming, music, gym, etc.) cost "
         "per month and per year, based on the last complete month.",
         _NoArgs, A.yearly_subscription_cost),
    Tool("get_big_purchases",
         "The user's 5 biggest one-off purchases (e.g. trips, shopping, dining), "
         "ignoring regular bills like rent and money moved between their own accounts.",
         _NoArgs, A.biggest_purchases),
    Tool("get_portfolio_allocation", "Investment holdings across all accounts: allocation by asset class, "
         "positions, concentration warnings, fees, unrealised gains, expected return and volatility.",
         _NoArgs, A.portfolio_allocation),
    Tool("suggest_rebalance", "Compare the current investment mix with a simple age- and risk-based target "
         "and list the shifts needed.", _NoArgs, A.suggest_rebalance),
    Tool("get_emergency_fund_status", "Months of essential expenses covered by liquid savings, and the shortfall "
         "versus a 6-month target.", _NoArgs, A.emergency_fund_status),
    Tool("plan_debt_payoff", "Simulate paying off all debts: minimum-only vs avalanche (highest rate first) vs "
         "snowball (smallest balance first), optionally with an extra monthly payment.",
         _DebtArgs, A.debt_payoff_plan),
    Tool("list_goals", "List the user's savings goals with ids, targets, dates and current progress.",
         _NoArgs, _list_goals),
    Tool("project_goal", "Monte Carlo projection for one goal: probability of success, pessimistic/median/"
         "optimistic outcomes, and the monthly contribution needed for ~80% odds. Supports what-if contributions.",
         _GoalArgs, A.project_goal),
    Tool("estimate_retirement_income", "Project retirement savings and the sustainable annual income "
         "(4% rule) in today's dollars versus current income.", _NoArgs, A.retirement_income_estimate),
    Tool("run_health_check", "Overall financial health score (0-100) with prioritised findings and suggestions "
         "across debt, safety net, investments, cash flow, budget, fees and goals.",
         _NoArgs, A.financial_health_check),
]

TOOLS_BY_NAME = {t.name: t for t in TOOLS}


def tool_schemas() -> list[dict]:
    return [t.schema() for t in TOOLS]


class ToolError(Exception):
    """Raised for bad tool names or arguments; reported back to the model."""


def run_tool(portfolio: Portfolio, name: str, args: dict[str, Any] | None) -> dict:
    tool = TOOLS_BY_NAME.get(name)
    if tool is None:
        raise ToolError(f"Unknown tool '{name}'. Available: {sorted(TOOLS_BY_NAME)}")
    try:
        parsed = tool.input_model.model_validate(args or {})
    except ValidationError as e:
        raise ToolError(f"Invalid arguments for {name}: {e.errors(include_url=False)}") from e
    try:
        return tool.handler(portfolio, **parsed.model_dump())
    except (KeyError, ValueError) as e:
        raise ToolError(str(e)) from e


def run_tool_json(portfolio: Portfolio, name: str, args: dict[str, Any] | None) -> tuple[str, bool]:
    """Run a tool and return (json_text, is_error) — the shape a tool_result needs."""
    try:
        return json.dumps(run_tool(portfolio, name, args), default=str), False
    except ToolError as e:
        return json.dumps({"error": str(e)}), True
