# Sideline

A full-stack virtual sportsbook built with React, TypeScript, Tailwind CSS, FastAPI, and SQLAlchemy. Phase 1 offers six fictional NFL matchups, mock American odds, persistent demo accounts, single bets, and score simulation. Every account starts with **$10,000 in virtual money**.

There are no payments, deposits, withdrawals, cryptocurrency, or external sports API integrations. Virtual funds have no cash value.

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

FastAPI creates `backend/sportsbook.db` and seeds fictional games automatically on first startup. No separate database installation or creation command is needed.

**Terminal 2 — frontend**

```sh
cd frontend
npm ci
npm run dev
```

Open **http://127.0.0.1:5173**. API documentation is at **http://127.0.0.1:8000/docs**. Keep both terminals running; press Control-C in each to stop.

The frontend proxies `/api` to FastAPI on port 8000. Use the same browser and hostname on subsequent visits to keep the same demo account. `localhost` and `127.0.0.1` have separate cookies.

## Try a complete bet

1. On **Sportsbook**, select a team's moneyline, spread, or a game's over/under.
2. Enter a virtual wager in **Bet slip**, or use a $25/$50/$100 shortcut. On mobile, tap **View bet slip** to jump to it.
3. Review potential profit and total return, then select **Place single bet**. The wager is deducted immediately.
4. Open **My Bets** to see the active bet. Reloading the browser or restarting the server preserves it.
5. Open **Simulator**, enter both final scores, and confirm the result. This permanently settles all bets on that game, across all demo accounts.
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

The simulator sends final scores to the same backend service. It grades pending bets, saves the final game result, and credits returns in one transaction. The React pages then refresh. Returning focus to the browser tab also refreshes data.

The database has four tables: `users` owns balances; `events` owns fixtures and results; `outcomes` holds individual market selections; `bets` stores each user's wager and a snapshot of its odds, line, label, potential return, and settlement result. Snapshotting preserves the agreed terms when odds integrations are added later.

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

Mock fixtures are generated for a future Sunday when an empty database is first opened. They persist unchanged afterward. They are not an actual NFL schedule. Once every fixture is final or past kickoff, start a fresh practice dataset by stopping the backend and using a new database filename:

```sh
# Run inside backend/ with the virtual environment active.
DATABASE_URL=sqlite:///./practice-2.db python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

This preserves the original database. Refresh the browser; a new account is created when its cookie does not match an account in the new database. Each fresh dataset can use a different filename.

## Configuration and PostgreSQL

Defaults need no environment configuration. Optional variables are shown in `backend/.env.example`. To use a `.env` file, copy that example to `.env` and start Uvicorn with `--env-file .env`, or export variables in your shell.

| Variable | Default | Purpose |
| --- | --- | --- |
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

Startup creates the tables and seeds the new database. This switches to a new store; it does not copy SQLite records. PostgreSQL execution has not been tested in this Phase 1 environment. Add Alembic migrations before evolving a database with data you need to preserve; `create_all` creates missing tables but does not migrate existing columns.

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

Replace `seed.py` with a fixture/odds provider when adding live data. Add sports through `Event.sport`, and introduce new market grading rules in the betting service. Keep all money mutations in backend transactions. Player props and parlays will need additional models and explicit rules rather than changes to frontend calculations. Authentication, administrative simulator permissions, migrations, and odds-version validation are sensible follow-up steps.

Implementation references: [Tailwind's Vite integration](https://tailwindcss.com/docs/installation/using-vite), [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/), and [SQLAlchemy database documentation](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html).
