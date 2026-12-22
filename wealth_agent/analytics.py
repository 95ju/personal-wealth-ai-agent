"""Financial analytics engine.

Pure functions over a `Portfolio`. Every figure the agent reports comes from
here — the language model explains and prioritises, but never does arithmetic
itself. That separation is what makes the numbers auditable and testable.

All return values are plain dicts/lists of JSON-serialisable values so they can
be handed straight to the model as tool results.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from math import sqrt

import numpy as np

from .models import Account, AccountType, AssetClass, Portfolio

# Money moving between the user's own accounts — not real income or spending.
INTERNAL_CATEGORIES = {"savings_transfer", "credit_card_payment"}
ESSENTIAL_CATEGORIES = {"housing", "utilities", "groceries", "insurance",
                        "healthcare", "transportation", "debt_payment"}

# Long-run nominal assumptions (annual expected return, annual volatility).
# Illustrative only — documented so the user can challenge them.
RETURN_ASSUMPTIONS: dict[AssetClass, tuple[float, float]] = {
    AssetClass.US_EQUITY: (0.07, 0.16),
    AssetClass.INTL_EQUITY: (0.065, 0.17),
    AssetClass.BONDS: (0.04, 0.06),
    AssetClass.CASH: (0.035, 0.005),
    AssetClass.SINGLE_STOCK: (0.08, 0.35),
    AssetClass.CRYPTO: (0.08, 0.60),
    AssetClass.REAL_ESTATE: (0.06, 0.12),
}
ASSET_CORRELATION = 0.6  # single simplified pairwise correlation
CONCENTRATION_LIMIT = 0.10  # flag any single position above 10% of investments
INFLATION = 0.025


def _r(x: float) -> float:
    return round(float(x), 2)


# --------------------------------------------------------------------------- #
# Balances & net worth
# --------------------------------------------------------------------------- #
def account_value(acct: Account) -> float:
    if acct.holdings:
        return _r(sum(h.market_value for h in acct.holdings))
    return _r(acct.balance)


def net_worth(p: Portfolio) -> dict:
    rows, assets, liabilities = [], 0.0, 0.0
    by_type: dict[str, float] = defaultdict(float)
    for a in p.accounts:
        v = account_value(a)
        signed = -v if a.is_liability else v
        rows.append({"id": a.id, "name": a.name, "type": a.type.value,
                     "value": _r(signed), "interest_rate": a.interest_rate})
        by_type[a.type.value] += signed
        if a.is_liability:
            liabilities += v
        else:
            assets += v
    return {
        "as_of": p.as_of.isoformat(),
        "total_assets": _r(assets),
        "total_liabilities": _r(liabilities),
        "net_worth": _r(assets - liabilities),
        "by_type": {k: _r(v) for k, v in by_type.items()},
        "accounts": rows,
    }


# --------------------------------------------------------------------------- #
# Cash flow, spending & budgets
# --------------------------------------------------------------------------- #
def _month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def complete_months(p: Portfolio) -> list[str]:
    """Months with full data (the current, partial month is excluded)."""
    current = _month_key(p.as_of)
    return sorted({_month_key(t.date) for t in p.transactions} - {current})


def monthly_cash_flow(p: Portfolio, months: int = 12) -> dict:
    agg: dict[str, dict[str, float]] = defaultdict(lambda: {"income": 0.0, "spending": 0.0})
    for t in p.transactions:
        if t.category in INTERNAL_CATEGORIES:
            continue
        bucket = agg[_month_key(t.date)]
        if t.amount > 0:
            bucket["income"] += t.amount
        else:
            bucket["spending"] += -t.amount
    keys = complete_months(p)[-months:]
    rows = []
    for k in keys:
        inc, sp = agg[k]["income"], agg[k]["spending"]
        rows.append({"month": k, "income": _r(inc), "spending": _r(sp), "net": _r(inc - sp),
                     "savings_rate": round((inc - sp) / inc, 3) if inc else 0.0})
    n = len(rows) or 1
    avg_inc = sum(r["income"] for r in rows) / n
    avg_sp = sum(r["spending"] for r in rows) / n
    return {
        "months": rows,
        "average_monthly_income": _r(avg_inc),
        "average_monthly_spending": _r(avg_sp),
        "average_monthly_net": _r(avg_inc - avg_sp),
        "average_savings_rate": round((avg_inc - avg_sp) / avg_inc, 3) if avg_inc else 0.0,
        "note": "Income is take-home pay (after tax and 401(k) deductions). "
                "Transfers between own accounts are excluded.",
    }


def spending_by_category(p: Portfolio, months: int = 3) -> dict:
    keys = set(complete_months(p)[-months:])
    totals: dict[str, float] = defaultdict(float)
    for t in p.transactions:
        if t.amount < 0 and t.category not in INTERNAL_CATEGORIES and _month_key(t.date) in keys:
            totals[t.category] += -t.amount
    n = len(keys) or 1
    grand = sum(totals.values()) or 1
    cats = sorted(({"category": c, "monthly_average": _r(v / n), "share": round(v / grand, 3)}
                   for c, v in totals.items()), key=lambda r: -r["monthly_average"])
    return {"period_months": sorted(keys), "categories": cats,
            "total_monthly_average": _r(sum(totals.values()) / n)}


def budget_status(p: Portfolio, month: str | None = None) -> dict:
    month = month or complete_months(p)[-1]
    actual: dict[str, float] = defaultdict(float)
    for t in p.transactions:
        if t.amount < 0 and _month_key(t.date) == month and t.category not in INTERNAL_CATEGORIES:
            actual[t.category] += -t.amount
    rows = []
    for cat, budget in sorted(p.budgets.items()):
        spent = actual.get(cat, 0.0)
        rows.append({"category": cat, "budget": _r(budget), "actual": _r(spent),
                     "variance": _r(budget - spent),
                     "status": "over" if spent > budget * 1.05 else "ok"})
    unbudgeted = {c: _r(v) for c, v in actual.items() if c not in p.budgets}
    return {"month": month, "categories": rows,
            "over_budget": [r["category"] for r in rows if r["status"] == "over"],
            "unbudgeted_spending": unbudgeted}


def search_transactions(p: Portfolio, query: str | None = None, category: str | None = None,
                        start_date: str | None = None, end_date: str | None = None,
                        limit: int = 25) -> dict:
    start = date.fromisoformat(start_date) if start_date else date.min
    end = date.fromisoformat(end_date) if end_date else date.max
    q = (query or "").lower()
    hits = [t for t in p.transactions
            if start <= t.date <= end
            and (not category or t.category == category)
            and (not q or q in t.description.lower())]
    total = sum(t.amount for t in hits)
    limit = max(1, min(limit, 100))
    return {"match_count": len(hits), "net_total": _r(total),
            "transactions": [t.model_dump(mode="json") for t in hits[-limit:]]}


# --------------------------------------------------------------------------- #
# Investments
# --------------------------------------------------------------------------- #
def _investment_holdings(p: Portfolio):
    for a in p.accounts:
        for h in a.holdings:
            yield a, h


def portfolio_allocation(p: Portfolio) -> dict:
    by_class: dict[str, float] = defaultdict(float)
    by_symbol: dict[str, dict] = {}
    total = cost = fee_weighted = 0.0
    for a, h in _investment_holdings(p):
        mv = h.market_value
        total += mv
        cost += h.cost_basis
        fee_weighted += mv * h.expense_ratio
        by_class[h.asset_class.value] += mv
        s = by_symbol.setdefault(h.symbol, {"symbol": h.symbol, "name": h.name,
                                            "asset_class": h.asset_class.value, "value": 0.0,
                                            "accounts": []})
        s["value"] += mv
        s["accounts"].append(a.id)
    total = total or 1.0
    positions = sorted(({**s, "value": _r(s["value"]), "weight": round(s["value"] / total, 3)}
                        for s in by_symbol.values()), key=lambda r: -r["value"])
    concentrated = [x for x in positions
                    if x["weight"] > CONCENTRATION_LIMIT
                    and x["asset_class"] in (AssetClass.SINGLE_STOCK.value, AssetClass.CRYPTO.value)]
    exp_ret, vol = expected_return_and_volatility({k: v / total for k, v in by_class.items()})
    return {
        "total_invested": _r(total),
        "total_cost_basis": _r(cost),
        "unrealized_gain": _r(total - cost),
        "allocation": {k: round(v / total, 3) for k, v in sorted(by_class.items(), key=lambda kv: -kv[1])},
        "positions": positions,
        "concentration_warnings": [
            f"{x['name']} is {x['weight']:.0%} of investments (guideline: <= {CONCENTRATION_LIMIT:.0%})"
            for x in concentrated],
        "weighted_expense_ratio": round(fee_weighted / total, 5),
        "annual_fees_estimate": _r(fee_weighted),
        "expected_annual_return": round(exp_ret, 4),
        "expected_annual_volatility": round(vol, 4),
        "assumptions": "Illustrative long-run nominal returns; not a forecast.",
    }


def expected_return_and_volatility(weights: dict[str, float]) -> tuple[float, float]:
    items = [(w, *RETURN_ASSUMPTIONS[AssetClass(c)]) for c, w in weights.items() if w > 0]
    mu = sum(w * r for w, r, _ in items)
    var = 0.0
    for i, (wi, _, si) in enumerate(items):
        for j, (wj, _, sj) in enumerate(items):
            rho = 1.0 if i == j else ASSET_CORRELATION
            var += wi * wj * si * sj * rho
    return mu, sqrt(var)


def suggest_rebalance(p: Portfolio) -> dict:
    """Compare current mix to a simple age/risk-based target allocation."""
    age = _age(p)
    stock_share = {"conservative": 100, "moderate": 110, "aggressive": 120}[p.profile.risk_tolerance] - age
    stock_share = min(max(stock_share, 30), 90) / 100
    target = {
        AssetClass.US_EQUITY.value: round(stock_share * 0.65, 3),
        AssetClass.INTL_EQUITY.value: round(stock_share * 0.30, 3),
        AssetClass.SINGLE_STOCK.value: round(stock_share * 0.05, 3),
        AssetClass.CRYPTO.value: 0.0,
        AssetClass.BONDS.value: round((1 - stock_share) * 0.9, 3),
        AssetClass.CASH.value: round((1 - stock_share) * 0.1, 3),
    }
    alloc = portfolio_allocation(p)
    total = alloc["total_invested"]
    current = alloc["allocation"]
    trades = []
    for cls in sorted(set(target) | set(current)):
        diff = target.get(cls, 0.0) - current.get(cls, 0.0)
        if abs(diff) >= 0.02:
            trades.append({"asset_class": cls, "current": current.get(cls, 0.0),
                           "target": target.get(cls, 0.0),
                           "action": "increase" if diff > 0 else "reduce",
                           "approx_amount": _r(abs(diff) * total)})
    return {"age": age, "risk_tolerance": p.profile.risk_tolerance, "target_allocation": target,
            "current_allocation": current, "suggested_shifts": trades,
            "notes": ["Rebalance inside retirement accounts first to avoid realising taxable gains.",
                      "Selling employer stock in the taxable account may trigger capital-gains tax."]}


# --------------------------------------------------------------------------- #
# Safety net & debt
# --------------------------------------------------------------------------- #
def _age(p: Portfolio) -> int:
    b = p.profile.birth_date
    return p.as_of.year - b.year - ((p.as_of.month, p.as_of.day) < (b.month, b.day))


def essential_monthly_expenses(p: Portfolio, months: int = 6) -> float:
    keys = set(complete_months(p)[-months:])
    total = sum(-t.amount for t in p.transactions
                if t.amount < 0 and t.category in ESSENTIAL_CATEGORIES and _month_key(t.date) in keys)
    return total / (len(keys) or 1)


def emergency_fund_status(p: Portfolio, target_months: int = 6) -> dict:
    liquid = sum(account_value(a) for a in p.accounts if a.type == AccountType.SAVINGS)
    essentials = essential_monthly_expenses(p)
    covered = liquid / essentials if essentials else 0.0
    target = essentials * target_months
    return {"liquid_savings": _r(liquid), "essential_monthly_expenses": _r(essentials),
            "months_covered": round(covered, 1), "target_months": target_months,
            "target_amount": _r(target), "shortfall": _r(max(0.0, target - liquid)),
            "status": "adequate" if covered >= target_months else
                      "building" if covered >= 3 else "low"}


def _simulate_payoff(debts: list[dict], budget: float, order_key) -> dict:
    debts = [dict(d) for d in debts]
    month, interest_paid, payoff_order = 0, 0.0, []
    while any(d["balance"] > 0.005 for d in debts) and month < 600:
        month += 1
        for d in debts:
            if d["balance"] > 0:
                i = d["balance"] * d["rate"] / 12
                d["balance"] += i
                interest_paid += i
        remaining = budget
        for d in debts:  # minimums first
            pay = min(d["minimum"], d["balance"])
            d["balance"] -= pay
            remaining -= pay
        for d in sorted((d for d in debts if d["balance"] > 0), key=order_key):
            if remaining <= 0:
                break
            pay = min(remaining, d["balance"])
            d["balance"] -= pay
            remaining -= pay
        for d in debts:
            if d["balance"] <= 0.005 and d["name"] not in [x["name"] for x in payoff_order]:
                payoff_order.append({"name": d["name"], "paid_off_month": month})
    return {"months_to_debt_free": month, "total_interest": _r(interest_paid), "payoff_order": payoff_order}


def debt_payoff_plan(p: Portfolio, extra_monthly_payment: float = 0.0) -> dict:
    debts = [{"name": a.name, "balance": account_value(a), "rate": a.interest_rate,
              "minimum": a.minimum_payment} for a in p.accounts if a.is_liability and account_value(a) > 0]
    minimums = sum(d["minimum"] for d in debts)
    budget = minimums + max(0.0, extra_monthly_payment)
    avalanche = _simulate_payoff(debts, budget, lambda d: -d["rate"])
    snowball = _simulate_payoff(debts, budget, lambda d: d["balance"])
    baseline = _simulate_payoff(debts, minimums, lambda d: -d["rate"])
    return {
        "debts": [{**d, "balance": _r(d["balance"])} for d in debts],
        "total_debt": _r(sum(d["balance"] for d in debts)),
        "monthly_minimums": _r(minimums),
        "extra_monthly_payment": _r(extra_monthly_payment),
        "minimum_only": baseline,
        "avalanche": avalanche,
        "snowball": snowball,
        "interest_saved_vs_minimums": _r(baseline["total_interest"] - avalanche["total_interest"]),
        "recommended_strategy": "avalanche" if avalanche["total_interest"] <= snowball["total_interest"] else "snowball",
    }


# --------------------------------------------------------------------------- #
# Goals & projections
# --------------------------------------------------------------------------- #
def goal_current_amount(p: Portfolio, goal) -> float:
    if goal.linked_account_ids:
        return sum(account_value(p.account(i)) for i in goal.linked_account_ids)
    return goal.current_amount


def _goal_assumptions(p: Portfolio, goal) -> tuple[float, float]:
    accts = [p.account(i) for i in goal.linked_account_ids]
    holdings = [h for a in accts for h in a.holdings]
    if not holdings:
        return RETURN_ASSUMPTIONS[AssetClass.CASH]
    total = sum(h.market_value for h in holdings)
    w: dict[str, float] = defaultdict(float)
    for h in holdings:
        w[h.asset_class.value] += h.market_value / total
    return expected_return_and_volatility(w)


def monte_carlo(start: float, monthly_contribution: float, months: int, annual_return: float,
                annual_vol: float, n_sims: int = 5_000, seed: int = 7) -> np.ndarray:
    """Final balances across simulations (lognormal monthly returns)."""
    rng = np.random.default_rng(seed)
    m_sigma = annual_vol / sqrt(12)
    m_mu = np.log1p(annual_return) / 12 - 0.5 * m_sigma ** 2
    balances = np.full(n_sims, float(start))
    for _ in range(max(months, 0)):
        growth = np.exp(rng.normal(m_mu, m_sigma, n_sims))
        balances = balances * growth + monthly_contribution
    return balances


def _months_between(a: date, b: date) -> int:
    return max(0, (b.year - a.year) * 12 + (b.month - a.month))


def project_goal(p: Portfolio, goal_id: str, monthly_contribution: float | None = None,
                 n_sims: int = 5_000) -> dict:
    goal = next((g for g in p.goals if g.id == goal_id), None)
    if goal is None:
        raise KeyError(f"Unknown goal id '{goal_id}'. Valid ids: {[g.id for g in p.goals]}")
    contrib = goal.monthly_contribution if monthly_contribution is None else monthly_contribution
    current = goal_current_amount(p, goal)
    months = _months_between(p.as_of, goal.target_date)
    mu, vol = _goal_assumptions(p, goal)
    finals = monte_carlo(current, contrib, months, mu, vol, n_sims)
    prob = float((finals >= goal.target_amount).mean())

    # Contribution needed for ~80% probability, via bisection on the same seed.
    lo, hi = 0.0, max(goal.target_amount / max(months, 1) * 2, 1.0)
    for _ in range(30):
        mid = (lo + hi) / 2
        if (monte_carlo(current, mid, months, mu, vol, 2_000) >= goal.target_amount).mean() >= 0.8:
            hi = mid
        else:
            lo = mid
    real_factor = (1 + INFLATION) ** (months / 12)
    return {
        "goal_id": goal.id, "goal": goal.name, "target_amount": _r(goal.target_amount),
        "target_date": goal.target_date.isoformat(), "months_remaining": months,
        "current_amount": _r(current), "monthly_contribution": _r(contrib),
        "assumed_annual_return": round(mu, 4), "assumed_annual_volatility": round(vol, 4),
        "probability_of_success": round(prob, 3),
        "projected_balance": {"pessimistic_p10": _r(np.percentile(finals, 10)),
                              "median_p50": _r(np.percentile(finals, 50)),
                              "optimistic_p90": _r(np.percentile(finals, 90))},
        "median_in_todays_dollars": _r(np.percentile(finals, 50) / real_factor),
        "monthly_contribution_for_80pct": _r(hi),
        "simulations": n_sims,
    }


def retirement_income_estimate(p: Portfolio) -> dict:
    goal = next(g for g in p.goals if g.id == "retire")
    proj = project_goal(p, "retire")
    median_real = proj["median_in_todays_dollars"]
    return {**proj,
            "safe_withdrawal_rate": 0.04,
            "estimated_annual_income_todays_dollars": _r(median_real * 0.04),
            "current_gross_income": _r(p.profile.annual_gross_income),
            "income_replacement_ratio": round(median_real * 0.04 / p.profile.annual_gross_income, 3),
            "retirement_age": p.profile.target_retirement_age, "current_age": _age(p),
            "goal_name": goal.name}


# --------------------------------------------------------------------------- #
# Overall health check
# --------------------------------------------------------------------------- #
def financial_health_check(p: Portfolio) -> dict:
    """Score 0-100 plus prioritised, explainable recommendations."""
    nw = net_worth(p)
    cf = monthly_cash_flow(p)
    ef = emergency_fund_status(p)
    alloc = portfolio_allocation(p)
    bud = budget_status(p)
    recs: list[dict] = []
    score = 100

    high_apr = [a for a in p.accounts if a.is_liability and a.interest_rate >= 0.10 and account_value(a) > 0]
    for a in high_apr:
        score -= 20
        recs.append({"priority": 1, "area": "debt",
                     "finding": f"{a.name} carries ${account_value(a):,.0f} at {a.interest_rate:.1%} APR.",
                     "suggestion": "Direct surplus cash here first; paying it off is a guaranteed "
                                   f"{a.interest_rate:.0%} return. Pay the full statement balance going forward."})
    if ef["status"] != "adequate":
        score -= 15 if ef["status"] == "low" else 8
        recs.append({"priority": 1 if ef["status"] == "low" else 2, "area": "safety_net",
                     "finding": f"Emergency fund covers {ef['months_covered']} months of essentials "
                                f"(target {ef['target_months']}).",
                     "suggestion": f"Build savings by ${ef['shortfall']:,.0f}; automate a larger monthly transfer."})
    for w in alloc["concentration_warnings"]:
        score -= 12
        recs.append({"priority": 2, "area": "investments", "finding": w,
                     "suggestion": "Consider gradually diversifying (e.g. sell in tranches, mindful of taxes). "
                                   "Your salary already depends on this company."})
    sr = cf["average_savings_rate"]
    if sr < 0.15:
        score -= 10
        recs.append({"priority": 2, "area": "cash_flow",
                     "finding": f"Take-home savings rate is {sr:.0%}.",
                     "suggestion": "Aim for 15-20% of take-home pay (401(k) contributions are already excluded)."})
    for cat in bud["over_budget"]:
        row = next(r for r in bud["categories"] if r["category"] == cat)
        score -= 3
        recs.append({"priority": 3, "area": "budget",
                     "finding": f"{cat} was ${-row['variance']:,.0f} over budget in {bud['month']}.",
                     "suggestion": f"Review recent {cat} transactions or adjust the budget to a realistic level."})
    if alloc["weighted_expense_ratio"] > 0.002:
        score -= 3
        recs.append({"priority": 3, "area": "fees",
                     "finding": f"Weighted fund expense ratio is {alloc['weighted_expense_ratio']:.2%}.",
                     "suggestion": "Check for lower-cost index options, especially the 401(k) bond fund."})
    for g in p.goals:
        proj = project_goal(p, g.id, n_sims=2_000)
        if proj["probability_of_success"] < 0.5:
            score -= 5 if g.priority == 1 else 3
            recs.append({"priority": g.priority, "area": "goals",
                         "finding": f"'{g.name}' has a {proj['probability_of_success']:.0%} chance of success "
                                    f"at ${proj['monthly_contribution']:,.0f}/month.",
                         "suggestion": f"About ${proj['monthly_contribution_for_80pct']:,.0f}/month gives ~80% odds; "
                                       "alternatively extend the date or lower the target."})
    recs.sort(key=lambda r: r["priority"])
    return {"score": max(0, min(100, score)),
            "net_worth": nw["net_worth"],
            "savings_rate": sr,
            "emergency_fund_months": ef["months_covered"],
            "recommendations": recs}


# --------------------------------------------------------------------------- #
# Subscriptions (first tool built during the lessons)
# --------------------------------------------------------------------------- #
def yearly_subscription_cost(p):
    last_month = complete_months(p)[-1]
    monthly = 0
    for t in p.transactions:
        if t.category == "subscriptions" and t.date.strftime("%Y-%m") == last_month:
            monthly = monthly + (-t.amount)
    return {"month_checked": last_month,
            "monthly_cost": round(monthly, 2),
            "yearly_cost": round(monthly * 12, 2)}


# --------------------------------------------------------------------------- #
# Biggest purchases (second tool built during the lessons)
# --------------------------------------------------------------------------- #
def amount_of(t):
    return t.amount


def biggest_purchases(p):
    skip = ["savings_transfer", "credit_card_payment",                              # moving own money
            "housing", "utilities", "insurance", "subscriptions", "debt_payment"]  # regular bills
    purchases = []
    for t in p.transactions:
        if t.amount < 0 and t.category not in skip:
            purchases.append(t)
    purchases.sort(key=amount_of)
    top5 = []
    for t in purchases[:5]:
        top5.append({"date": str(t.date), "description": t.description, "amount": -t.amount})
    return {"biggest_purchases": top5}
