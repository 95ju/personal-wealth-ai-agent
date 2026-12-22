# Personal Wealth AI Agent

**An AI agent that takes a question in plain language, decides by itself which financial calculation to run, and explains the result.**

![Dashboard: summary cards, color-coded priorities and a spending chart](docs/dashboard.png)

> All data in this project is **fictional** ("Jordan Avery", invented banks and shops).
> This is an educational project, not financial advice.

## What it does

- 💬 **Answers money questions in plain language.** Ask *"What were my biggest purchases?"* and the agent picks the right tool from its menu of 16 tools, runs it, and answers.
- 📊 **Dashboard** (Streamlit) with summary cards (net worth, savings, debt, health score), color-coded priorities, a spending chart and a question box for the agent.
- 🩺 **Health check** that scores finances from 0 to 100 and ranks what to fix first (for example, paying off a 24.5% credit card before investing).
- 📥 **Bank file importer** that reads a bank CSV export, turns the Debit/Credit columns into amounts, reads the dates, and guesses each payment's category with keyword rules.

## How it works

The app is split into parts, each with one job, like a small office:

| Part | File | Job |
|---|---|---|
| 🗄️ Filing cabinet | `data/` | The (fictional) financial records |
| 🧮 Accountant | `wealth_agent/analytics.py` | All the math, as tested Python functions |
| 📋 Menu | `wealth_agent/tools.py` | The tools the agent can choose from: a name and description for each |
| 🧑‍💼 Advisor | `wealth_agent/agent.py` | Reads the question, chooses a tool, explains the result |
| 📥 Translator | `wealth_agent/importer.py` | Turns a bank CSV export into the app's format |
| 🛎️ Front desks | `dashboard.py`, `wealth_agent/cli.py` | The web page and the command line |
| 🔍 Inspector | `tests/` | 53 automatic tests |

**Key design rule: the AI never does the math.** Language models are good with words but can get numbers wrong, so every number comes from a tested Python function. The agent only **chooses** which calculation to run and **explains** the result.

## What I built myself

I built this project step by step while learning AI development, with **Claude Code** as my coding partner. I led the project: I chose the features, made the design decisions and designed the tests. My own contributions include:

- 🧾 **A subscriptions tool**: yearly cost of subscriptions ($108/month = $1,296/year in the sample data)
- 🛍️ **A biggest-purchases tool**: top one-off purchases. I decided to skip regular bills and transfers between one's own accounts, so the list shows the surprising spending.
- 🔍 **Three tests**: an exact-amount check, a "always sorted biggest first" rule, and a "rent always comes out negative" rule for the importer
- 🎨 **Dashboard design choices**: biggest-first chart sorting, priorities colored by urgency
- 🏷️ **Category rules for the importer**, such as treating a credit card bill payment as a transfer and not a new purchase

## Privacy

- Only **fictional** data is used and committed.
- A **privacy lock** in `.gitignore` blocks any file named `data/private_*.csv`, so a real bank export can never be committed by accident.
- I check for personal data before every save.

## How to run it

Requires Python 3.10 or newer.

```bash
pip install -r requirements.txt
```

```bash
streamlit run dashboard.py
```

```bash
python -m wealth_agent ask "What were my biggest purchases?" --show-tools
```

```bash
python -m pytest -q
```

The free **offline advisor** is used by default and picks tools by keyword. The code also includes an optional advisor that uses Claude through the Anthropic API, which needs an API key and is not used in this free version.

## Limitations and next ideas

- The free advisor matches **keywords**, so questions phrased in unexpected ways may go to the wrong tool or the general health check.
- Category rules only know shops they have seen. A new shop is labelled "other" until a keyword is added.
- Projections use simple, fixed return assumptions. Taxes and inflation-adjusted goals are not modelled.
- Ideas for later: a free local AI model for real language understanding, conversation memory, more realistic projections.
