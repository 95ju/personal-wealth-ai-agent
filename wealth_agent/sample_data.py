"""Deterministic generator for a FICTIONAL person's finances.

"Jordan Avery" does not exist; every institution, fund and ticker below is
invented. The generator is seeded, so the same seed always produces the same
data — that makes tests and demos reproducible.

The profile is deliberately built with a few realistic problems for the agent
to discover: an over-concentrated employer stock position, a credit-card
balance at a high APR, dining spending well over budget, and an emergency
fund that is below the recommended level.
"""
from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

from .models import (
    Account,
    AccountType,
    AssetClass,
    Goal,
    Holding,
    Portfolio,
    Profile,
    Transaction,
)

AS_OF = date(2026, 11, 26)
HISTORY_START = date(2025, 12, 1)

DEFAULT_DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "sample_portfolio.json"


def _accounts() -> list[Account]:
    return [
        Account(id="chk", name="Everyday Checking", institution="Maplewood Bank",
                type=AccountType.CHECKING, balance=4_820.55, interest_rate=0.0001),
        Account(id="sav", name="High-Yield Savings", institution="Maplewood Bank",
                type=AccountType.SAVINGS, balance=9_400.00, interest_rate=0.041),
        Account(id="brk", name="Taxable Brokerage", institution="Northstar Invest",
                type=AccountType.BROKERAGE, balance=0, holdings=[
                    Holding(symbol="NSTM", name="Northstar Total US Market Index", asset_class=AssetClass.US_EQUITY,
                            quantity=82, price=268.40, cost_basis=17_900, expense_ratio=0.0003),
                    Holding(symbol="NSIX", name="Northstar International Index", asset_class=AssetClass.INTL_EQUITY,
                            quantity=95, price=61.25, cost_basis=5_400, expense_ratio=0.0006),
                    Holding(symbol="LMNA", name="Lumina Robotics (employer stock)", asset_class=AssetClass.SINGLE_STOCK,
                            quantity=210, price=142.10, cost_basis=14_700),
                    Holding(symbol="QBTC", name="Quarry Bitcoin Trust", asset_class=AssetClass.CRYPTO,
                            quantity=40, price=52.80, cost_basis=1_600, expense_ratio=0.0025),
                    Holding(symbol="CASH", name="Sweep cash", asset_class=AssetClass.CASH,
                            quantity=1_250, price=1.0, cost_basis=1_250),
                ]),
        Account(id="401k", name="Lumina 401(k)", institution="Harborline Retirement",
                type=AccountType.RETIREMENT, balance=0, holdings=[
                    Holding(symbol="HT2060", name="Harborline Target 2060 Fund", asset_class=AssetClass.US_EQUITY,
                            quantity=1_480, price=31.75, cost_basis=38_000, expense_ratio=0.0012),
                    Holding(symbol="HBND", name="Harborline Aggregate Bond", asset_class=AssetClass.BONDS,
                            quantity=620, price=24.10, cost_basis=15_500, expense_ratio=0.0045),
                ]),
        Account(id="roth", name="Roth IRA", institution="Northstar Invest",
                type=AccountType.RETIREMENT, balance=0, holdings=[
                    Holding(symbol="NSTM", name="Northstar Total US Market Index", asset_class=AssetClass.US_EQUITY,
                            quantity=48, price=268.40, cost_basis=10_200, expense_ratio=0.0003),
                    Holding(symbol="NSIX", name="Northstar International Index", asset_class=AssetClass.INTL_EQUITY,
                            quantity=70, price=61.25, cost_basis=4_000, expense_ratio=0.0006),
                ]),
        Account(id="cc", name="Rewards Visa", institution="Crestline Card Services",
                type=AccountType.CREDIT_CARD, balance=6_340.00, interest_rate=0.2449, minimum_payment=190),
        Account(id="stu", name="Student Loan", institution="Federal Loan Servicer (fictional)",
                type=AccountType.LOAN, balance=18_750.00, interest_rate=0.0505, minimum_payment=240),
        Account(id="car", name="Auto Loan", institution="Ridgeway Credit Union",
                type=AccountType.LOAN, balance=11_200.00, interest_rate=0.069, minimum_payment=385),
    ]


# category -> (monthly mean, spread, payee names, account)
_VARIABLE_SPEND = {
    "groceries": (620, 90, ["FreshCart Market", "Greenleaf Grocers", "Corner Pantry"], "cc"),
    "dining": (540, 140, ["Basil & Brick", "Noodle Theory", "Morning Ritual Cafe", "Taco Orbit"], "cc"),
    "transportation": (210, 50, ["Volt Fuel", "CityTransit Pass", "ParkRight"], "cc"),
    "shopping": (330, 160, ["Arcadia Outfitters", "HomeNest", "Pixel Depot"], "cc"),
    "entertainment": (140, 60, ["Starlight Cinemas", "Live at the Vault", "GameForge"], "cc"),
    "healthcare": (85, 60, ["Wellspring Pharmacy", "Northside Clinic copay"], "chk"),
    "personal_care": (70, 25, ["Clip Joint", "Glow Studio"], "cc"),
}

_FIXED_MONTHLY = [
    # (day, description, category, amount, account)
    (1, "Parkview Apartments rent", "housing", -2_150.00, "chk"),
    (3, "BrightGrid Electric", "utilities", None, "chk"),
    (5, "FiberLink Internet", "utilities", -70.00, "chk"),
    (6, "Pulse Mobile", "utilities", -55.00, "cc"),
    (8, "Shieldwell Auto & Renters Insurance", "insurance", -165.00, "chk"),
    (10, "StreamBox + MusicWave + CloudVault", "subscriptions", -48.97, "cc"),
    (12, "IronHouse Gym", "subscriptions", -59.00, "cc"),
    (15, "Student loan payment", "debt_payment", -240.00, "chk"),
    (18, "Ridgeway auto loan payment", "debt_payment", -385.00, "chk"),
    (20, "Transfer to High-Yield Savings", "savings_transfer", -400.00, "chk"),
    (22, "Rewards Visa payment", "credit_card_payment", None, "chk"),
]

BUDGETS = {
    "housing": 2_150, "utilities": 230, "groceries": 600, "dining": 350,
    "transportation": 250, "shopping": 300, "entertainment": 150,
    "subscriptions": 100, "insurance": 165, "healthcare": 100,
    "personal_care": 75, "travel": 200,
}


def _month_starts(start: date, end: date) -> list[date]:
    months, cur = [], start.replace(day=1)
    while cur <= end:
        months.append(cur)
        cur = (cur.replace(day=28) + timedelta(days=4)).replace(day=1)
    return months


def _transactions(rng: random.Random) -> list[Transaction]:
    txns: list[Transaction] = []
    counter = 0

    def add(d: date, desc: str, cat: str, amt: float, acct: str) -> None:
        nonlocal counter
        if d > AS_OF:
            return
        counter += 1
        txns.append(Transaction(id=f"t{counter:05d}", date=d, account_id=acct,
                                description=desc, category=cat, amount=round(amt, 2)))

    for month in _month_starts(HISTORY_START, AS_OF):
        # Semi-monthly net paycheck (gross 118k, after tax, 401k and benefits)
        for day in (1, 15):
            add(month.replace(day=day), "Lumina Robotics payroll", "income", 3_465.00, "chk")
        if month.month == 3:
            add(month.replace(day=15), "Lumina Robotics annual bonus (net)", "income", 6_800.00, "chk")
        add(month.replace(day=28), "Maplewood HYSA interest", "interest", 31.0 + rng.uniform(-3, 3), "sav")

        card_spend = 0.0
        for day, desc, cat, amt, acct in _FIXED_MONTHLY:
            if desc == "BrightGrid Electric":
                winter = month.month in (12, 1, 2, 7, 8)
                amt = -(115 if winter else 75) - rng.uniform(0, 25)
            if desc == "Rewards Visa payment":
                # Pays a bit less than the full statement -> revolving balance
                amt = -round(card_spend * 0.93, 2)
            if acct == "cc" and amt is not None:
                card_spend += -amt
            add(month.replace(day=day), desc, cat, amt, acct)

        for cat, (mean, spread, payees, acct) in _VARIABLE_SPEND.items():
            monthly_total = max(20.0, rng.gauss(mean, spread / 2))
            if cat == "shopping" and month.month in (11, 12):
                monthly_total *= 1.6  # holiday season
            n = rng.randint(3, 9)
            weights = [rng.random() + 0.2 for _ in range(n)]
            for w in weights:
                amt = monthly_total * w / sum(weights)
                day = rng.randint(1, 28)
                add(month.replace(day=day), rng.choice(payees), cat, -amt, acct)
                if acct == "cc":
                    card_spend += amt

        if month.month in (4, 8):
            add(month.replace(day=rng.randint(5, 20)), "Skyway Airlines + Harbor Inn", "travel",
                -rng.uniform(900, 1_500), "cc")

    txns.sort(key=lambda t: (t.date, t.id))
    return txns


def build_portfolio(seed: int = 42) -> Portfolio:
    rng = random.Random(seed)
    return Portfolio(
        as_of=AS_OF,
        profile=Profile(name="Jordan Avery (fictional)", birth_date=date(1992, 5, 14),
                        risk_tolerance="moderate", target_retirement_age=60,
                        annual_gross_income=118_000),
        accounts=_accounts(),
        transactions=_transactions(rng),
        budgets=BUDGETS,
        goals=[
            Goal(id="efund", name="Emergency fund (6 months of expenses)", target_amount=30_000,
                 target_date=date(2027, 12, 31), monthly_contribution=400, priority=1, linked_account_ids=["sav"]),
            Goal(id="house", name="House down payment", target_amount=70_000,
                 target_date=date(2030, 6, 30), current_amount=0, monthly_contribution=600, priority=2),
            Goal(id="retire", name="Retire at 60", target_amount=2_000_000,
                 target_date=date(2052, 5, 14), monthly_contribution=1_475, priority=1,
                 linked_account_ids=["401k", "roth"]),
        ],
    )


def save_portfolio(portfolio: Portfolio, path: Path = DEFAULT_DATA_PATH) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(portfolio.model_dump_json(indent=2))
    return path


def load_portfolio(path: Path = DEFAULT_DATA_PATH) -> Portfolio:
    """Load the portfolio from disk, generating the fictional sample if missing."""
    if not path.exists():
        return build_portfolio()
    return Portfolio.model_validate(json.loads(path.read_text()))
