# Sideline

A full-stack virtual sportsbook built with React, TypeScript, Tailwind CSS, FastAPI, and SQLAlchemy. Real NFL schedules and scores come from ESPN, with automatic final-score settlement. Odds are fixed demo prices, not actual sportsbook odds. Every account starts with **$10,000 in virtual money**. An offline demo mode offers fictional games and manual score simulation.

There are no payments, deposits, withdrawals, or cryptocurrency. Virtual funds have no cash value.

## Run on your Mac

Install Python **3.11+**, Node.js **22 LTS or newer**, and npm. This project was tested with Python 3.12 and Node 23. Use two Terminal windows.

**Terminal 1 — backend**

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

`requirements-lock.txt` pins the tested Python dependencies. `requirements.txt` records the direct dependency ranges for future upgrades.

FastAPI creates `backend/sportsbook.db` automatically. No separate database installation or creation command is needed. Start each Terminal at the repository root before running its commands.

**Terminal 2 — frontend**

```sh
cd frontend
npm ci
npm run dev
```

Open **http://127.0.0.1:5173**. API documentation is at **http://127.0.0.1:8000/docs**. Keep both terminals running; press Control-C in each to stop.

The frontend proxies `/api` to FastAPI on port 8000. Use the same browser and hostname on subsequent visits to keep the same demo account. `localhost` and `127.0.0.1` have separate cookies.

## Real NFL schedules and scores

The default `NFL_DATA_MODE=live` loads every remaining published week of the current NFL season, plus the previous seven days of results, from the [ESPN scoreboard feed](https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard). No API key is required. The backend checks current scores every 60 seconds and the remaining schedule every three minutes; the browser refreshes every 30 seconds while visible. Scores are subject to provider delays.

Use **Season week** above the Upcoming, Live, and Results tabs to select a week or **All weeks**. The selection applies to all three tabs and team search, and is preserved in the page URL after a reload. Games are ordered by kickoff time. Week labels come from the provider's season calendar, so January games keep the correct season year and postponed games retain their official week. Playoff rounds appear when the provider publishes their matchups; undetermined playoff opponents cannot be listed in advance. Games with an unconfirmed kickoff remain visible but closed for betting.

Real games offer **moneyline only, at fixed demo odds of −110 for either team**. These prices do not reflect team strength or a bookmaker. Spread and total markets display a dash because this integration does not supply them. Betting closes at kickoff, when play starts, or if a game's last successful update is over five minutes old.

Final scores settle pending bets and credit virtual returns automatically in one database transaction. Repeated updates cannot pay twice. Cancelled games refund stakes (recorded as pushes); postponed or suspended games stay pending until a final result or cancellation arrives. Unfinished games missing from the date window are checked individually through the provider's summary feed, including after a long backend outage. Scores already settled are retained if the provider later corrects a result; corrections currently require manual reconciliation.

If ESPN is unavailable or returns invalid data, saved games and scores remain visible, a delayed-update notice appears, and the backend retries automatically. It never substitutes fictional games for a failed real feed. The initial season import may take longer than subsequent score refreshes. ESPN's public endpoint is undocumented and can change. Public access does not establish permission for automated access or reuse; obtain appropriate permission or substitute a licensed provider. Run one backend worker to avoid redundant provider polling.

Existing fictional games, wagers, and balances are preserved. The `event_feeds` table links real games to unique provider IDs, and the additive `event_schedules` table stores season/week metadata without altering existing tables. Week information is backfilled on saved games when their weeks are refreshed. Live mode displays real games; demo mode displays fictional games. My Bets retains all account history. The Simulator cannot settle real games, even through a direct API request.

For offline practice and manual score simulation, start the backend with:

```sh
# Inside backend/ with the virtual environment active:
NFL_DATA_MODE=demo python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The six fictional fixtures are seeded once in demo mode. Switch modes by restarting the backend. Uvicorn loads `.env` files only when started with `--env-file .env`.

## Try a complete bet

1. On **Sportsbook**, select a team's demo moneyline. In demo mode, spread and total selections are available too.
2. Enter a virtual wager in **Bet slip**, or use a $25/$50/$100 shortcut. On mobile, tap **View bet slip** to jump to it.
3. Review potential profit and total return, then select **Place single bet**. The wager is deducted immediately.
4. Open **My Bets** to see the active bet. Reloading the browser or restarting the server preserves it.
5. In live mode, wait for the real game's final score to settle bets automatically. In demo mode, open **Simulator**, enter both final scores, and confirm the result. Settlement applies across all demo accounts.
6. Return to **My Bets → Completed** to see the result and payout. The sportsbook's **Results** tab shows final scores.

You may add several selections to the slip, but each has its own wager and placement button. They are independent singles; the application never combines picks into a parlay.

## Project structure

```text
backend/
  app/
    main.py                 FastAPI app, startup, CORS
    database.py             Database engine and per-request sessions
    models.py               User, Event, Outcome, Bet tables
    schemas.py              Validated request and response contracts
    dependencies.py         Browser demo account cookie
    seed.py                 Fictional NFL fixture and odds provider
    services/nfl.py          ESPN schedule/score adapter and background refresh
    routers/api.py          HTTP endpoints
    services/betting.py     Quotes, placement, grading, balance updates
  tests/                    Isolated API, calculation, and concurrency tests
  requirements.txt          Direct dependencies
  requirements-lock.txt     Tested dependency versions
frontend/
  src/
    App.tsx                 Navigation and shared account/game/bet state
    api.ts                  Typed HTTP client
    types.ts                API data types
    format.ts               Currency, odds, date display helpers
    components/             GameCard, BetSlip, TeamBadge
    pages/                  Sportsbook, MyBets, Simulator
    styles.css              Tailwind and responsive visual styling
  e2e/                      Desktop and mobile browser workflow tests
  vite.config.ts            React, Tailwind, local API proxy
  playwright.config.ts      Isolated end-to-end test servers
```

## How the pieces communicate

```mermaid
flowchart LR
    UI[React pages and bet slip] -->|JSON over /api| API[FastAPI routes and validation]
    API --> Rules[Backend betting service]
    Rules --> ORM[SQLAlchemy session]
    ORM --> DB[(SQLite / PostgreSQL)]
    DB --> ORM
    ORM --> API
    API -->|Account, quotes, bets, results| UI
```

React displays games and collects picks and wagers. The slip requests a debounced quote from FastAPI; the frontend does not calculate payouts. Placement sends only an outcome ID, wager amount, and unique request ID. FastAPI looks up the odds, checks the game and balance, calculates the return again, then saves the bet and balance deduction together. React reloads the account and bet history after each successful mutation.

The NFL feed sends final scores to the same backend service used by the demo simulator. It grades pending bets, saves the final game result, and credits returns in one transaction. The React pages refresh periodically and when returning focus to the browser tab.

The database has six tables: `users` owns balances; `events` owns fixtures and results; `event_feeds` links real events to ESPN IDs and refresh metadata; `event_schedules` stores season/week labels; `outcomes` holds individual market selections; `bets` stores each user's wager and a snapshot of its odds, line, label, potential return, and settlement result. Snapshotting preserves the agreed terms when odds integrations are added later.

## Betting rules and balance integrity

- **Moneyline:** the chosen team must win. A tied final score is a push.
- **Spread:** add the selection's signed line to its team's final score, then compare with the opponent. Equality is a push.
- **Total:** compare combined final points with the selected over/under line. Equality is a push.
- **Positive odds:** profit = wager × odds / 100. A $100 bet at +150 returns $250 total.
- **Negative odds:** profit = wager × 100 / |odds|. A $100 bet at -200 returns $150 total.
- Profit is rounded to the nearest cent, with half cents rounded up. Money is stored as integer cents and calculated with Python `Decimal`.
- A win credits the wager plus profit. A loss credits nothing. A push refunds the wager. The wager was already deducted at placement.
- Wagers must be positive, have at most two decimal places, and fit the available balance. Game betting closes at the stored kickoff time or when a result is simulated.
- A conditional balance update prevents simultaneous bets from overdrawing an account. A database constraint also prohibits a negative balance.
- Placement and settlement both lock the event through a conditional database write. A simultaneous placement is either included in settlement or rejected after the game closes.
- Placement request IDs prevent duplicate charges when retrying the same submission. The bet slip preserves that ID after a failed request. Reusing the ID for a different wager is rejected.
- A game can transition to final once. Repeating settlement cannot pay a bet twice.

## Demo accounts and scope

Phase 1 intentionally uses browser demo accounts, without signup or passwords. An HttpOnly, SameSite cookie holds a random account identifier; balances and bets live in the database, not local storage. Another browser/private window gets another $10,000 account. Clearing the cookie creates a new account; it does not delete the old database records. There is no account recovery or cross-device login yet.

The app and its shared, unauthenticated simulator are intended for local development. Authentication and administrator permissions should be added before exposing it as a multi-user hosted service. Local commands bind to the loopback interface.

In demo mode, mock fixtures are generated for a future Sunday when a database has no fictional fixtures. They persist unchanged afterward. They are not an actual NFL schedule. Once every fictional fixture is final or past kickoff, start a fresh practice dataset by stopping the backend and using a new database filename:

```sh
# Run inside backend/ with the virtual environment active.
NFL_DATA_MODE=demo DATABASE_URL=sqlite:///./practice-2.db python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

This preserves the original database. Refresh the browser; a new account is created when its cookie does not match an account in the new database. Each fresh dataset can use a different filename.

## Configuration and PostgreSQL

Defaults need no environment configuration. Optional variables are shown in `backend/.env.example`. To use a `.env` file, copy that example to `.env` and start Uvicorn with `--env-file .env`, or export variables in your shell.

| Variable | Default | Purpose |
| --- | --- | --- |
| `NFL_DATA_MODE` | `live` | `live` for ESPN games/scores, `demo` for fictional games and Simulator |
| `DATABASE_URL` | Absolute path to `backend/sportsbook.db` | SQLAlchemy database connection |
| `CORS_ORIGINS` | Local frontend URLs on port 5173 | Comma-separated allowed frontend origins |
| `COOKIE_SECURE` | `false` | Use `true` when eventually serving through HTTPS |
| `API_TARGET` | `http://127.0.0.1:8000` | Vite development proxy destination |

SQLAlchemy models and service queries use portable SQL. The PostgreSQL driver is included. After creating an empty local PostgreSQL database, run:

```sh
# Run inside backend/ with the virtual environment active.
export DATABASE_URL='postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/sideline'
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Startup creates missing tables and imports real games (or seeds fictional games in demo mode). This switches to a new store; it does not copy SQLite records. PostgreSQL execution has not been tested in this environment. Add Alembic migrations before changing existing columns; `create_all` creates missing tables but does not migrate existing columns.

## Tests and production build

**Backend:**

```sh
cd backend
source .venv/bin/activate
python -m pytest -q
```

Tests use temporary SQLite files and do not touch your app database. They cover American odds, rounding, all markets, pushes, invalid stakes and scores, insufficient funds, account isolation, persistence, duplicate requests, repeated settlement, kickoff closure, concurrent wagers, and placement racing with settlement. The current test dependency stack emits an upstream TestClient deprecation warning; the tests pass.

**Frontend:**

```sh
cd frontend
npm run build
npm run test:e2e
```

The build performs strict TypeScript checking and generates `frontend/dist/`. Browser tests require **Google Chrome installed on your Mac** and the backend virtual environment created at `backend/.venv`. They start their own servers on ports **8001 and 5174**, use a separate temporary database, and exercise the full betting and settlement flow at desktop and mobile sizes. Screenshots are saved under the ignored `frontend/test-results/` directory. No browser download is required when Chrome is installed.

For a local production-build preview, keep the backend on port 8000 and run `npm run preview` in `frontend/`. This is a local preview; the app has not been deployed.

## Extension points

The ESPN adapter lives in `services/nfl.py`; `seed.py` supplies offline fictional fixtures. A licensed odds provider can replace the fixed demo moneylines and add spread/total markets. Add sports through `Event.sport`, and introduce new market grading rules in the betting service. Keep all money mutations in backend transactions. Player props and parlays will need additional models and explicit rules rather than changes to frontend calculations. Authentication, administrative simulator permissions, migrations, and odds-version validation are sensible follow-up steps.

Implementation references: [Tailwind's Vite integration](https://tailwindcss.com/docs/installation/using-vite), [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/), and [SQLAlchemy database documentation](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html).
