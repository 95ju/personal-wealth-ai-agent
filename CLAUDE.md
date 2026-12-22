# Personal Wealth AI Agent — learning project

## About the user
- A complete beginner learning to build AI apps with Claude Code.
- Goal: understand how to build a first AI agent, not just receive finished code.

## Rules for Claude
1. Keep everything FREE: no paid API keys, no paid services.
   Use the stand-in (offline) advisor and the practice Claude.
2. Teach, don't just build. Use very simple language and concrete examples.
3. Introduce only ONE new idea at a time. Explain every technical word.
4. Explain what you will do BEFORE running any command, then show the result.
5. Ask one simple question to check understanding, and wait for the user's OK
   before moving on.
6. Keep sessions to about 20 minutes. Avoid unnecessary complexity.

## Data
- All data is fictional ("Jordan Avery"). Never use real financial data in this
  cloud workspace or on GitHub (user chose Option 1 in the privacy talk).
- Fake bank export: data/sample_bank_export.csv (Jordan's Oct 2026 payments) in an
  invented English format inspired by French banks (user's bank: a French bank):
  `Date,Description,Debit,Credit`, dates DD/MM/YYYY, no minus signs (Debit = money out).
  The importer must translate Debit -> negative amount, Credit -> positive.
- Privacy lock: .gitignore blocks data/private_*.csv. Any real file must use that name
  and must only ever be used on the user's own computer.

## Progress so far
- Lesson 1: an app is split into parts (filing cabinet, accountant, menu, advisor, front desk)
- Lesson 2: data and JSON (minus sign = money out)
- Lesson 3: Python functions (def, inputs, return)
- Lesson 4: tools, tool use, API, API key, app vs agent
- Lesson 5: CLAUDE.md, loops (for), conditions (if, ==, and), comments (#)
- DONE: first tool built by the user: `get_yearly_subscription_cost`
  (recipe in analytics.py, menu entry in tools.py, keyword rule + template in agent.py).
  Result: Jordan's subscriptions cost $108/month = $1,296/year.
- The user knows the 3 steps: recipe → menu entry (name + description) → try it.
- Lesson 6: libraries (Pandas, Streamlit, NumPy... not using Pandas/Streamlit yet),
  lists ([], append, sort, [:5]), names use _ not spaces, computers follow rules not meaning.
- DONE: second tool, led by the user: `get_big_purchases` (recipe `biggest_purchases`).
  User chose option B: skip transfers between own accounts AND regular bills (rent etc.).
  User chose keyword "biggest purchase". Result: two trips (~$2,600) top the list.
- Lesson 7: tests ("the inspector"), assert, pytest (. = pass, F = fail),
  indentation (4 spaces after a line ending with ":", e.g. def/for/if).
  All 50 tests passed after the two new tools (the "every tool runs" test grew by 2).
- DONE: user's first test `test_subscription_cost` in tests/test_analytics.py
  (monthly == 107.97, plus bonus: yearly == monthly * 12). Now 51 tests, all passing.
- Lesson 8: two kinds of tests (Kind 1 "exact answer" vs Kind 2 "rule"); gym question
  answered correctly (exact check fails, rule check passes; fix = update the expectation).
  .append() explained.
- DONE: user's second test `test_big_purchases_sorted` (Kind 2: amounts biggest first).
  Now 52 tests, all passing; 2 designed by the user.
- Lesson 9: repository (online project folder), private vs public (user chose PRIVATE
  for now, PUBLIC later to show employers), git = universal tool (not a Claude thing),
  commit = save point/photo with a caption, push = send commits to GitHub, two copies
  (workspace vs GitHub; GitHub only changes on push), don't panic at scary messages.
- DONE: project saved at github.com/95ju/wealth-agent (private, branch main).
  The Claude GitHub App is installed with access to wealth-agent only.
  Commit author: 95ju <95ju@users.noreply.github.com> (keeps the real email private).
- From now on: at the end of each lesson, update this bookmark, then commit + push
  (always explain and ask for the user's OK before pushing).
- Recap done: the agent works end to end (v1) but is not "finished". What makes it an
  agent = it takes a plain-language question and chooses the tool itself (NOT the API key).
  The free stand-in chooses by keywords; real AI understanding is built but switched off.

- Lesson 10: installing a library (pip = Python's "App Store", PyPI), import vs install,
  libraries bring others along (Streamlit brought Pandas), version numbers.
  Matplotlib/Pandas mentioned as other libraries. requirements.txt = shopping list of libraries.
- DONE: first Streamlit page `dashboard.py` (title + net worth card, $118,064).
  Streamlit only displays; our recipes calculate. Run here with
  `streamlit run dashboard.py --server.headless true` and screenshot with Playwright.

- Lesson 11: charts, x-axis (what) vs y-axis (how much), ascending vs descending,
  "-" before a name = reverse order, reading a library's docs to find a built-in option.
- DONE: spending bar chart in dashboard.py (st.bar_chart on spending_by_category),
  sorted biggest first (user's design choice: descending, sort="-monthly_average").
- Explained: where changes go -> looks = dashboard.py, formulas = analytics.py,
  facts = JSON data file (user first said analytics.py for a savings change; corrected).
  Full file map reviewed; tools list lives in tools.py (menu), agent.py = the advisor.
  Same file structure as a chat+paste project; Claude Code just saves/runs for you.
- Lesson 12 (10 min): columns (st.columns(4)) -> 4 cards side by side in dashboard.py:
  Net worth $118,064, Savings $9,400, Total debt $36,290, Health score 28/100.
- Lesson 13: input box (st.text_input), `if question:` = only answer when something
  was typed. DONE: "Ask your agent" box at the bottom of dashboard.py, using the free
  OfflineWealthAgent; shows "Tool used: ..." (the agent's decision) + the answer.
  Tested with "What were my biggest purchases?" -> get_big_purchases (the user's tool).
  Screenshot script for typed questions: Playwright fills the input, presses Enter,
  viewport height ~1250 so the answer fits.
- Explained: examples of AI agents (travel, shopping, calendar, research, Claude Code,
  banking, transaction monitoring). Recommending alone does NOT make an agent; rules can
  recommend. Agent = chooses the tool itself from a plain-language question.
- Lesson 14: if / elif / else (traffic-light analogy), colored boxes st.error/st.warning/
  st.info by priority (1 red, 2 orange, 3 blue). health check now computed once
  (`health = ...`) and reused. Top 5 shown -> 4 red + 1 orange; no blue because [:5]
  cuts off the priority-3 items (user first guessed "only 2 urgent"; corrected).
  DASHBOARD COMPLETE: cards, priorities, chart, question box.
- Lesson 15 (privacy talk): where data travels (own computer green, cloud orange,
  GitHub red), git remembers everything (never commit real data), CSV + header,
  Debit/Credit columns vs our minus-sign rule, .gitignore wildcard `*`.
  User chose Option 1: fake bank file in a realistic format, no real data.
  Created data/sample_bank_export.csv (60 rows) + .gitignore lock (tested with
  git check-ignore). User first thought data/my_bank.csv would be protected (it is NOT;
  corrected: the name must start with private_).
- Lesson 16: reading a file row by row (open + csv.DictReader, header = labels),
  float() turns text into a number, empty text counts as "no" in an if.
  DONE: wealth_agent/importer.py with import_bank_csv(path) (the "translator", its own
  file with one job): Debit -> negative, Credit -> positive. Reads 60 payments; money in
  6,959.64 matches October income. Dates are still kept as DD/MM/YYYY text.
  Git `??` = untracked (new file, not in any photo yet) explained.
  NEXT ideas: turn the text dates into real dates, guess categories with keyword rules
  (bank files have none), skip transfers between own accounts, then feed the imported
  payments into the dashboard/agent.
- Lesson 17: protect before you change (test first), len() = how many items, the
  "always green" trap (assert we found something before checking it).
  DONE: user's third test tests/test_importer.py::test_importer_rent_is_negative (Kind 2).
  Now 53 tests, all passing; 3 designed by the user.
  The user asked "is there personal data?" before saving -> the real bank name was found
  in this file and removed (see roadmap note). The user wants privacy checked before saves.
- Lesson 18: text dates sort like a dictionary (character by character, so the day
  decides before the month; user found "05/12 before 09/01" bug). datetime.strptime(text,
  "%d/%m/%Y").date() -> real date; pattern pieces %d %m %Y (US banks: "%m/%d/%Y"; user
  didn't know at first, explained). DONE: importer.py now returns real dates; 53 tests pass.

- Lesson 19: lookup table = Python dictionary {keyword: category}, .lower(), .items(),
  first match wins so ORDER MATTERS ("insurance" before "rent": "Renters" contains "rent").
  User picked: Noodle Theory -> dining, Volt Fuel -> transportation, Visa payment -> skip
  (credit_card_payment). DONE: CATEGORY_RULES + guess_category() in importer.py; each
  imported payment now has a "category". Score vs truth: 60/60 (honest caveat: rules were
  written knowing the shops; unknown shops -> "other", e.g. "Sushi Palace"; user first
  said dining, corrected: computers follow rules, not meaning; fix = add a keyword).
- Lesson 20: adding up per category with "envelopes" (dict + .get(category, 0)),
  SKIP list for own-account transfers. DONE: dashboard.py section "From a bank file (CSV)":
  importer -> categories -> envelopes -> bar chart sorted biggest first (October: housing
  $2,150 on top). User asked "what's an importer?" -> explained as the translator at the
  border (bring the bank file into the app's language). User answered the SKIP question.
  NEXT: plan step 3, polish README.md (shop window for employers).

## Plan to the finish line (agreed: ~5 lessons of ~20 min, user asked "when are we finished?")
1. DONE: Categories via keyword rules (own transfers labelled so the app skips them)
2. DONE: Connect the importer to the dashboard (page shows data from a CSV file)
3. DONE: Polish README.md (shop window for employers). Lesson 21: README + Markdown
   explained. User chose opening sentence A (interview sentence) and to MENTION Claude
   Code honestly ("built while learning with Claude Code; I led it"). Added
   docs/dashboard.png (fictional data only). Full privacy audit before saving: current
   files clean, commit author = no-reply email; old commits 68719fe + ac1e1c3 still
   contain the bank name (private) -> removed by step 4.
4. DONE: Fresh copy without old history: the project now lives in the NEW repo
   github.com/95ju/personal-wealth-ai-agent (private for now, one clean first commit,
   CLAUDE.md included by the user's choice). The old repo 95ju/wealth-agent is a private
   archive only (its history contains the bank name): never make it public, keep working here.
5. DONE: Made public by the user (Lesson 23; verified: visibility public, HTTP 200 for
   a logged-out visitor). Public link: github.com/95ju/personal-wealth-ai-agent
   => PROJECT COMPLETE. The repo is PUBLIC: never commit personal data here.
   Optional extras only if the user asks: free live link, free local AI model,
   conversation memory, keyword fixes, more realistic projections, a third tool.
Steps can be merged or skipped if the user wants to go faster. Extras after that are optional.

## User's computer
- Mac (older model), Terminal uses bash. Has Python 3.8.10 only (too old for this project).
  Installing a newer Python from python.org did not work; the user chose to stop trying.
  => Do NOT try the local-Mac route again. Run everything in the cloud workspace and
  show screenshots. Optional later lesson: free cloud hosting (Streamlit Community Cloud
  or GitHub Codespaces) to get a live link, only if the user wants.

## Roadmap (chosen by the user, in this order)
1. DONE: Streamlit dashboard (free): 4 cards, color-coded priorities, sorted spending
   chart, "Ask your agent" box. Built + tested here, shown with screenshots.
2. Import the user's own CSV (bank export) via the dashboard.
   PRIVACY: real data only on the user's own computer; never uploaded to the cloud
   workspace, never committed (add to .gitignore). Update the Data rule above at that step.
3. Polish README.md, then make the repo public to show employers.
   BEFORE GOING PUBLIC: old commits (from 68719fe on) contain the user's real bank name
   in CLAUDE.md (removed from the current files later). Publish a FRESH copy without the
   old history so it disappears. Never write the user's bank name in any file again.
Ideas for later: keyword fix ("lose my job", "survive"), free local AI model,
conversation memory, more realistic projections, a third tool led by the user.
