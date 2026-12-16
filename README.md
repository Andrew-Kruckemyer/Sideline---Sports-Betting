# Sideline

An NFL picks and payout calculator built with React, TypeScript, Tailwind, FastAPI, and SQLAlchemy. The board shows nflverse results, Sideline's winner picks and probabilities, and DraftKings moneylines supplied by The Odds API.

Sideline previews payouts for any positive stake with up to two decimal places. Users can review their picks in DraftKings, which handles wager placement.

## Run locally on your Mac

Requires Python 3.12+ and Node 22+ with npm. The pinned NumPy/SciPy versions require Python 3.12 or later. Use two terminals:

```sh
cd "/Users/andrewkruckemyer/Documents/Sideline---Sports-Betting/backend"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```sh
cd "/Users/andrewkruckemyer/Documents/Sideline---Sports-Betting/frontend"
npm ci
npm run dev
```

Open **http://127.0.0.1:5173**. API docs: **http://127.0.0.1:8000/docs**. Keep both terminals running; Control-C stops a server. SQLite is initialized automatically at `backend/sportsbook.db`.

The first live startup downloads historical licensed datasets and trains the model in a background task. Allow time for the first load. Later starts reuse downloaded history and the latest saved model. A startup/network failure never substitutes filler prices.

The browser remembers the picks in your slip on the same hostname. The board and slip use the latest available schedule and prices on refresh.

## What the winner model does

`backend/app/predictions/` implements the pipeline:

1. **Download:** published nflverse schedules/results, weekly team stats, and game-week injury reports, beginning with the 2016 season and including the current season. The releases are listed in [DATA_SOURCES.md](DATA_SOURCES.md).
2. **Build pregame features:** Elo rating difference, home field / neutral venue, rest difference, recent point margin, offensive EPA per play, defensive EPA allowed per play, passing EPA per dropback, rushing EPA per carry, passing completion percentage over expectation, turnovers per play, sack rate, and advanced-history coverage. The enriched candidate also uses each team's reported out/questionable player counts, whether a QB is reported out, and whether the schedule-listed QB differs from its previous listed QB. Prior games are weighted toward recent form; Elo regresses toward average between seasons and small samples shrink toward neutral priors.
3. **Select:** compare an Elo baseline, regularized base logistic models, and injury/QB logistic models at four regularization strengths on the season immediately before the test season. Choose the lowest validation Brier score.
4. **Test:** evaluate the selected configuration on the most recent completed season, excluded from model/parameter selection. Training means and scales use only the training partition. Earlier results within the test season update rolling features/Elo for subsequent games, while fitted classifier weights remain fixed throughout the test.
5. **Refit:** after recording the held-out report, fit the selected configuration on all available eligible completed games, including the current season, for upcoming predictions.
6. **Serve:** save a versioned JSON model, probabilities, and data cutoffs. The enriched model is used only when both teams have a current game-week injury report; otherwise the base model supplies the probability. The board suggests the team with the higher probability. Models and raw data are ignored by Git and regenerated locally.

As a conservative date-level rule, features for a game use only strictly earlier game dates. Results from the current UTC date are excluded until the next date. The system does not ingest the matchup's own results or its own postgame statistics into its prediction, and market moneylines/spreads/totals are never predictors. Tied games update Elo as draws but are excluded from binary classifier fitting and probability metrics. Moneyline probabilities are conditional on a decisive result; tied final scores refund virtual wagers.

**Current measured report:** training data through **November 9, 2026**, 2,897 completed games. The 2024 validation season selected the injury/QB logistic candidate with C=0.03. On 284 decisive 2025 games: **63.7% accuracy**, Brier **0.218**, log loss **0.623**. The previous base candidate measured 63.0% accuracy and Brier 0.220; Elo's Brier was 0.230. These are held-out historical results, not a promise for future games. The latest report, calibration bins, limitations, and current-season monitoring metrics are exposed at `/api/model`; the board shows its main figures.

Historical public files include corrections and revisions, not archived snapshots of exactly what was published before each kickoff. The injury release has a game-week label but no publication timestamp, so the historical evaluation assumes the final game-week report was available before kickoff. That assumption may overstate real pregame accuracy, especially early in a week. Schedule-listed QBs are projections, not confirmed starters. Weather forecasts are displayed and archived but are not a trained model input. No market odds or player-tracking metrics are used, and this has not been shown to beat sportsbook prices.

## Data freshness and licensed provider

- The schedule/results snapshot is checked every **five minutes**. The browser refreshes every **30 seconds** while visible.
- A changed completed-result snapshot triggers a model refresh at the next successful schedule check. Advanced team stats are checked at least every **15 minutes**. Repeated checks do not make the upstream publisher release data earlier.
- The app shows the newest **game date included**, the newest **advanced-stat game date included**, and feed refresh time separately. These are different from a file's download timestamp.
- nflverse is a published-results source here, **not live play-by-play**. After kickoff, betting closes and the board waits for a published final. It does not invent live scores, cancellations, or confirmed kickoff times.
- If a kickoff time is unknown, a team cannot be matched, the model is missing, a prediction's results cutoff is over 14 days old, or the schedule refresh is over 15 minutes old, the game is unavailable for betting.
- Missing advanced stats are represented with neutral priors and coverage features, not fabricated records. The global stats cutoff is not a guarantee that every team's latest game has a published stat row.
- For later weeks, predictions use currently available team information and will change as additional games are played.
- For outdoor US venues with known coordinates and games within seven days, the board fetches hourly National Weather Service forecasts and stores dated snapshots. Forecasts refresh when the feed checks the schedule, subject to a one-hour cache. NWS outages do not block game updates. Domes, unknown venues, and international games have no NWS forecast.
- Current injury reports may arrive later than the schedule. The base model supplies probabilities until both teams have a report for that game week. The board labels schedule-listed QBs as projected.

[Provider update documentation](https://nflreadr.nflverse.com/articles/nflverse_data_schedule.html) describes upstream publication timing. [Data attribution and licensing](DATA_SOURCES.md) identifies the actual releases and transformations. No API key or paid subscription is required for these published release downloads. Run a single backend worker to avoid duplicate polling/training.

The direct ESPN client and URLs have been removed. Existing fixtures are reconciled to the licensed schedule using identifiers and matchup/week metadata, preserving event IDs, bets, and balances. Unmatched legacy fixtures leave the active board; pending virtual wagers on those retired fixtures are refunded once. Existing settled bet audit records are retained. Provider corrections do not regrade already settled bets automatically.

## Building a slip

To load DraftKings moneylines, get an API key from [The Odds API](https://the-odds-api.com/). Put `ODDS_API_KEY=<your key>` in `backend/.env` and start Uvicorn with `--env-file .env` from `backend/`. Sideline fetches pregame moneylines at most every two hours while NFL fixtures are scheduled. Each refresh also requests DraftKings outcome IDs for the slip links. The board shows when the last quote was checked and closes the offer when a successful refresh removes it, the quote expires, or the game reaches kickoff. The schedule, results, and winner model are available without a key.

The NFL board puts model win probabilities, DraftKings prices, and break-even probabilities side by side. The board opens on the next scheduled week. Use the Season week menu or its arrows to jump between weeks, or select **All weeks** for the full board. Results opens the latest completed games when no week is selected. Completed games show any DraftKings prices saved before kickoff. The Model performance page contains the held-out report, baseline comparisons, and calibration.

Add one pick to preview a single, or combine 2–10 picks from different games to preview a parlay. Selecting another outcome from the same game asks you to confirm the replacement. On mobile, the slip bar shows the pick count and projected payout. **View bet slip** opens a drawer. Enter a hypothetical stake to preview profit and total payout. The stake stays in the slip as you change picks. Parlay payouts multiply the decimal equivalents of each leg’s American odds and round once to the nearest cent.

The slip compares the model win probability with the break-even probability implied by the posted payout. A parlay model probability multiplies its moneyline probabilities, assuming independent games. The model excludes ties, and a combined model estimate requires a prediction for each leg. Spread and total probabilities are unavailable.

**Open in DraftKings** shows a handoff with two steps. For a fresh slip, open DraftKings, select **Bet Slip → Clear All**, and return to Sideline. **Import picks** adds the current Sideline picks using the feed’s outcome IDs. DraftKings keeps any picks already in its slip. Users review current odds, eligibility, and payout there. **Copy slip** keeps the matchup, market, selection, and displayed odds available when an outcome link is missing.

Existing virtual bet records and their API endpoints are retained for compatibility.

## Project structure and communication

```text
backend/app/
  main.py                    Startup and FastAPI application
  database.py                Portable SQLAlchemy engine and sessions
  models.py                  Accounts, fixtures, outcomes, bets, parlays, predictions
  schemas.py                 Validated HTTP contracts
  routers/api.py             /events, /feed, /model, /me, /bets, /parlays, simulator
  services/nfl.py            Licensed schedule/result importer and background task
  services/weather.py        NWS forecast lookup and snapshot archive
  services/betting.py        Single quotes, debits, grading, credits
  services/parlays.py        Parlay quotes, placement, leg grading, credits
  predictions/data.py        Licensed CSV downloads, validation, caching, attribution metadata
  predictions/model.py       Chronological features, training, evaluation, inference
  predictions/runtime.py     Refresh cadence, active model, freshness status
  predictions/train.py       Manual/offline training command
  seed.py                    Fictional offline fixtures
backend/tests/               Betting, provider, migration, and model tests
frontend/src/
  App.tsx                    Shared state, navigation, periodic refresh
  api.ts, types.ts           Typed HTTP client and response shapes
  components/ModelPanel.tsx  Model cutoffs, held-out results, inputs, limitations
  components/GameCard.tsx    Win probabilities, DraftKings moneylines, QB/weather context
  components/BetSlip.tsx     Single/parlay preview and DraftKings links
  slip.ts                    Payout estimates, probability comparisons, link formatting
  pages/Sportsbook.tsx       NFL game board
```

React calls FastAPI through Vite's `/api` proxy. A background worker fetches licensed data, updates model predictions, stores forecast snapshots, and persists prices/results through SQLAlchemy. The browser computes projected payouts from the feed prices. Restart FastAPI after updating the code to create the additive DraftKings outcome ID table and refresh the odds feed, then reload the browser.

## Train manually or offline

From `backend/` with the environment active:

```sh
# Refresh the licensed releases and retrain.
python -m app.predictions.train

# Use only already downloaded files.
python -m app.predictions.train --offline

# Rebuild with an earlier date cutoff; future/same-date results are excluded.
python -m app.predictions.train --offline --as-of 2026-10-01
```

Files live under `backend/data/nflverse/` by default. Each download has metadata with its URL, attribution/license link, SHA-256 hash, retrieval time, and HTTP metadata. Models live under `models/winner-<version>.json`; `models/winner.json` is the atomic active pointer. Archive the data directory if you need to reproduce a historical model against identical source revisions. Background refresh will resume the current-date model; stop the server or use a separate `NFL_DATA_DIR` when experimenting with old cutoffs.

## Evaluate injuries and QB changes

From `backend/` with the Python environment active:

```sh
python -m app.predictions.backtest
python -m app.services.forecast_evaluation
```

The first command replays 2021–2025 using the cached nflverse CSVs. It trains each season's models only on earlier seasons and holds their weights fixed for that season. All logistic variants use the same fixed regularization value. It compares Elo, base logistic, injuries only, QB change only, and injuries plus QB change on the same games. Enhanced models train on games with the relevant inputs and use the base prediction when those inputs are missing. The historical report includes all-game scores and a separate comparison restricted to games with both inputs. Ties are listed in the export and excluded from scoring.

By default it writes three files under `backend/data/evaluation/historical/`: `report.json` with per-season metrics, coverage, and SHA-256 fingerprints of the cached data, `predictions.csv` with per-game outputs and model versions, and `calibration.svg`. Use `--output` to save a separate run. Required CSVs must already be cached. Historical injury publication times are unknown, and scheduled QB values can be revised after kickoff. Treat this replay as exploratory, including the 2024 and 2025 seasons used in prior development.

The second command grades the prospective forecasts saved by the live backend. At the first successful live model refresh, the backend prepares comparison models fitted to earlier seasons. For each game, it retains the latest pair the running backend observes between 70 and 60 minutes before kickoff. The record includes both probabilities, model versions, input values, and when the source snapshot was checked. A missed window is skipped and a superseded kickoff is excluded. Keep the live API running during the window, even if no browser is open. The report updates when published final scores reach SQLite. This experiment runs separately from the model used on the NFL board.

## Offline demo, configuration, PostgreSQL

For fictional fixtures with mock moneyline/spread/total prices and manual Simulator:

```sh
NFL_DATA_MODE=demo python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Demo mode never downloads data or automatically settles games. Simulator cannot settle real games. To get a fresh fictional dataset without deleting the original database, set `DATABASE_URL=sqlite:///./practice-2.db` when starting demo mode.

Optional environment variables are in `backend/.env.example`. Export them, or pass `--env-file .env` to Uvicorn.

| Variable | Default | Purpose |
| --- | --- | --- |
| `NFL_DATA_MODE` | `live` | Licensed real fixtures/model estimates or fictional demo |
| `NFL_DATA_DIR` | `backend/data/nflverse` | CSV cache and JSON models |
| `ODDS_API_KEY` | Unset | Enables DraftKings pregame moneylines through The Odds API |
| `DATABASE_URL` | Absolute `backend/sportsbook.db` path | SQLAlchemy connection |
| `CORS_ORIGINS` | Local frontend origins on port 5173 | Allowed browser origins |
| `COOKIE_SECURE` | `false` | Set true with HTTPS |
| `API_TARGET` | `http://127.0.0.1:8000` | Vite dev proxy target |

For an already-created empty PostgreSQL database, export `DATABASE_URL='postgresql+psycopg://USER:PASSWORD@localhost:5432/sideline'`. The driver is included. This changes the store; it does not transfer existing SQLite data. PostgreSQL execution remains untested here. Add Alembic migrations before modifying existing table columns.

## Verification

```sh
# Inside backend/, environment active:
python -m pytest -q

# Inside frontend/:
npm run build
npm run test:e2e
```

Backend tests use isolated temporary databases and synthetic data; they do not require network access. They test parlay placement, idempotency, push reduction, one-time payout, prior-game-only features, same-day exclusion, no test-season influence on model selection, market-odds exclusion, virtual margin conversion, injury/QB fallback, weather snapshots, legacy migration, balance/payout integrity, and stale-price rejection. A dependency-level TestClient deprecation warning may appear.

Browser tests require Google Chrome and `backend/.venv`. They run isolated servers on ports 8001/5174, testing desktop/mobile layouts, the model-probability display, week filters, outages, stake previews, parlay probability comparisons, and DraftKings handoff and copy behavior. Test screenshots live under ignored `frontend/test-results/`. The frontend build includes strict TypeScript checks.

## Scope

This is a local portfolio/research application with browser demo accounts, not production authentication. Add authentication and admin permissions before multi-user public hosting. Spreads/totals for real games, props, confirmed-QB and weather model features, and real bookmaker comparisons are future work. Improve models only against properly separated validation data; keep test results visible even when they are disappointing.
