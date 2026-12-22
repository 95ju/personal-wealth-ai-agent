"""The translator: reads a bank CSV export and turns it into our app's language.

Bank format:  Date,Description,Debit,Credit   (no minus signs)
Our format:   one amount per payment, minus sign = money out
"""
import csv
from datetime import datetime


# Lookup table: if the description contains the keyword -> it gets that category.
# ORDER MATTERS: the first match wins, so specific keywords go first
# (e.g. "insurance" before "rent", because "Renters Insurance" contains "rent").
CATEGORY_RULES = {
    "transfer to": "savings_transfer",      # own money moving: skipped by the app
    "visa payment": "credit_card_payment",  # own money moving: skipped (user's decision)
    "payroll": "income",
    "bonus": "income",
    "interest": "interest",
    "insurance": "insurance",
    "rent": "housing",
    "loan": "debt_payment",
    "electric": "utilities",
    "internet": "utilities",
    "mobile": "utilities",
    "streambox": "subscriptions",
    "gym": "subscriptions",
    "freshcart": "groceries",
    "grocers": "groceries",
    "pantry": "groceries",
    "noodle": "dining",                     # user's decision
    "basil": "dining",
    "cafe": "dining",
    "taco": "dining",
    "fuel": "transportation",               # user's decision
    "transit": "transportation",
    "parkright": "transportation",
    "outfitters": "shopping",
    "homenest": "shopping",
    "pixel": "shopping",
    "cinemas": "entertainment",
    "live at": "entertainment",
    "gameforge": "entertainment",
    "pharmacy": "healthcare",
    "clinic": "healthcare",
    "clip joint": "personal_care",
    "glow": "personal_care",
    "airlines": "travel",
}


def guess_category(description):
    text = description.lower()
    for keyword, category in CATEGORY_RULES.items():
        if keyword in text:
            return category
    return "other"


def import_bank_csv(path):
    payments = []
    with open(path) as f:
        for row in csv.DictReader(f):
            if row["Debit"]:
                amount = -float(row["Debit"])
            else:
                amount = float(row["Credit"])
            payments.append({"date": datetime.strptime(row["Date"], "%d/%m/%Y").date(),
                             "description": row["Description"],
                             "category": guess_category(row["Description"]),
                             "amount": amount})
    return payments
