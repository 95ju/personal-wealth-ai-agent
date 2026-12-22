"""Domain models for the Personal Wealth AI Agent.

Everything the agent knows about the user's finances is represented here.
The analytics layer only ever reads these models; nothing mutates them, which
keeps the agent strictly read-only (it can advise, never move money).
"""
from __future__ import annotations

from datetime import date
from enum import Enum

from pydantic import BaseModel, Field


class AccountType(str, Enum):
    CHECKING = "checking"
    SAVINGS = "savings"
    BROKERAGE = "brokerage"
    RETIREMENT = "retirement"
    CREDIT_CARD = "credit_card"
    LOAN = "loan"


LIABILITY_TYPES = {AccountType.CREDIT_CARD, AccountType.LOAN}


class AssetClass(str, Enum):
    US_EQUITY = "us_equity"
    INTL_EQUITY = "intl_equity"
    BONDS = "bonds"
    CASH = "cash"
    SINGLE_STOCK = "single_stock"
    CRYPTO = "crypto"
    REAL_ESTATE = "real_estate"


class Holding(BaseModel):
    symbol: str
    name: str
    asset_class: AssetClass
    quantity: float
    price: float
    cost_basis: float  # total cost paid for the position
    expense_ratio: float = 0.0  # annual, as a fraction (0.0003 = 0.03%)

    @property
    def market_value(self) -> float:
        return round(self.quantity * self.price, 2)


class Account(BaseModel):
    id: str
    name: str
    institution: str
    type: AccountType
    balance: float  # positive number; for liabilities this is the amount owed
    interest_rate: float = 0.0  # APR / APY as a fraction
    minimum_payment: float = 0.0
    holdings: list[Holding] = Field(default_factory=list)

    @property
    def is_liability(self) -> bool:
        return self.type in LIABILITY_TYPES


class Transaction(BaseModel):
    id: str
    date: date
    account_id: str
    description: str
    category: str
    amount: float  # positive = money in, negative = money out


class Goal(BaseModel):
    id: str
    name: str
    target_amount: float
    target_date: date
    current_amount: float = 0.0  # used only when no accounts are linked
    monthly_contribution: float
    priority: int = 2  # 1 = high, 3 = low
    linked_account_ids: list[str] = Field(default_factory=list)


class Profile(BaseModel):
    name: str
    birth_date: date
    risk_tolerance: str  # conservative | moderate | aggressive
    target_retirement_age: int
    annual_gross_income: float


class Portfolio(BaseModel):
    """The full financial picture for one (fictional) person."""

    as_of: date
    profile: Profile
    accounts: list[Account]
    transactions: list[Transaction]
    budgets: dict[str, float]  # category -> monthly budget
    goals: list[Goal]

    def account(self, account_id: str) -> Account:
        for acct in self.accounts:
            if acct.id == account_id:
                return acct
        raise KeyError(f"Unknown account id: {account_id}")
