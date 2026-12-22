import math
from datetime import date

import pytest

from wealth_agent import analytics as A
from wealth_agent.models import Account, AccountType
from wealth_agent.sample_data import build_portfolio


@pytest.fixture(scope="module")
def p():
    return build_portfolio()


def test_data_is_deterministic():
    a, b = build_portfolio(seed=1), build_portfolio(seed=1)
    assert a.model_dump() == b.model_dump()
    assert build_portfolio(seed=2).transactions != a.transactions


def test_no_transactions_after_as_of(p):
    assert max(t.date for t in p.transactions) <= p.as_of


def test_net_worth_balances(p):
    nw = A.net_worth(p)
    assert nw["net_worth"] == pytest.approx(nw["total_assets"] - nw["total_liabilities"], abs=0.01)
    assert nw["total_liabilities"] == pytest.approx(6_340 + 18_750 + 11_200)
    # liabilities are shown as negative values per account
    assert all(r["value"] < 0 for r in nw["accounts"] if r["type"] in ("loan", "credit_card"))


def test_investment_account_value_comes_from_holdings(p):
    roth = p.account("roth")
    assert A.account_value(roth) == pytest.approx(48 * 268.40 + 70 * 61.25)


def test_cash_flow_excludes_internal_transfers(p):
    cf = A.monthly_cash_flow(p)
    assert len(cf["months"]) == 11  # Dec 2025 - Oct 2026; Nov 2026 is partial
    assert all(m["month"] != "2026-11" for m in cf["months"])
    oct_ = next(m for m in cf["months"] if m["month"] == "2026-10")
    manual = sum(-t.amount for t in p.transactions
                 if t.date.strftime("%Y-%m") == "2026-10" and t.amount < 0
                 and t.category not in A.INTERNAL_CATEGORIES)
    assert oct_["spending"] == pytest.approx(manual, abs=0.01)


def test_spending_shares_sum_to_one(p):
    s = A.spending_by_category(p)
    assert sum(c["share"] for c in s["categories"]) == pytest.approx(1.0, abs=0.01)
    assert s["categories"][0]["category"] == "housing"


def test_budget_flags_dining(p):
    b = A.budget_status(p)
    assert b["month"] == "2026-10"
    assert "dining" in b["over_budget"]


def test_search_transactions_filters(p):
    r = A.search_transactions(p, category="housing")
    assert r["match_count"] == 12
    assert r["net_total"] == pytest.approx(-2_150 * 12)
    r = A.search_transactions(p, query="noodle", start_date="2026-10-01", end_date="2026-10-31", limit=2)
    assert len(r["transactions"]) <= 2
    assert all("Noodle" in t["description"] for t in r["transactions"])


def test_allocation_weights_and_concentration(p):
    a = A.portfolio_allocation(p)
    assert sum(a["allocation"].values()) == pytest.approx(1.0, abs=0.01)
    assert any("Lumina" in w for w in a["concentration_warnings"])
    assert 0 < a["expected_annual_volatility"] < 0.4


def test_emergency_fund_is_low(p):
    ef = A.emergency_fund_status(p)
    assert ef["status"] == "low"
    assert ef["shortfall"] == pytest.approx(ef["target_amount"] - ef["liquid_savings"], abs=0.01)


def test_debt_avalanche_beats_minimums(p):
    d = A.debt_payoff_plan(p, extra_monthly_payment=500)
    assert d["avalanche"]["total_interest"] < d["minimum_only"]["total_interest"]
    assert d["avalanche"]["months_to_debt_free"] < d["minimum_only"]["months_to_debt_free"]
    assert d["avalanche"]["payoff_order"][0]["name"] == "Rewards Visa"  # highest APR first


def test_debt_simulation_single_loan_matches_amortisation():
    # Amortisation: n = -ln(1 - rP/A) / ln(1 + r)  ->  22.4, i.e. 23 payments
    debts = [{"name": "x", "balance": 10_000, "rate": 0.12, "minimum": 500}]
    r = A._simulate_payoff(debts, 500, lambda d: 0)
    expected = math.ceil(-math.log(1 - 0.01 * 10_000 / 500) / math.log(1.01))
    assert r["months_to_debt_free"] == expected == 23


def test_monte_carlo_zero_volatility_matches_compound_formula():
    finals = A.monte_carlo(1_000, 100, 12, annual_return=0.0, annual_vol=0.0, n_sims=10)
    assert finals == pytest.approx([2_200] * 10)


def test_goal_projection_reacts_to_contributions(p):
    low = A.project_goal(p, "retire", monthly_contribution=500, n_sims=1_000)
    high = A.project_goal(p, "retire", monthly_contribution=5_000, n_sims=1_000)
    assert high["probability_of_success"] > low["probability_of_success"]
    b = high["projected_balance"]
    assert b["pessimistic_p10"] <= b["median_p50"] <= b["optimistic_p90"]


def test_goal_linked_accounts(p):
    goal = next(g for g in p.goals if g.id == "efund")
    assert A.goal_current_amount(p, goal) == pytest.approx(9_400)


def test_unknown_goal_raises(p):
    with pytest.raises(KeyError):
        A.project_goal(p, "yacht")


def test_health_check_prioritises_credit_card(p):
    h = A.financial_health_check(p)
    assert 0 <= h["score"] <= 100
    assert h["recommendations"][0]["area"] == "debt"
    priorities = [r["priority"] for r in h["recommendations"]]
    assert priorities == sorted(priorities)


def test_healthy_profile_scores_higher(p):
    healthy = p.model_copy(deep=True)
    healthy.accounts = [a for a in healthy.accounts if not a.is_liability and a.id != "brk"]
    healthy.accounts.append(Account(id="sav2", name="Reserve", institution="x",
                                    type=AccountType.SAVINGS, balance=40_000))
    assert A.financial_health_check(healthy)["score"] > A.financial_health_check(p)["score"]


def test_rebalance_reduces_single_stock(p):
    r = A.suggest_rebalance(p)
    shift = next(s for s in r["suggested_shifts"] if s["asset_class"] == "single_stock")
    assert shift["action"] == "reduce"
    assert r["age"] == 34
    assert A._age(p) == date(2026, 11, 26).year - 1992


# Test written during the lessons, for the user's first tool
def test_subscription_cost(p):
    result = A.yearly_subscription_cost(p)
    assert result["monthly_cost"] == 107.97
    assert result["yearly_cost"] == round(result["monthly_cost"] * 12, 2)


# Test written during the lessons, for the user's second tool
def test_big_purchases_sorted(p):
    items = A.biggest_purchases(p)["biggest_purchases"]
    amounts = []
    for item in items:
        amounts.append(item["amount"])
    assert amounts == sorted(amounts, reverse=True)
