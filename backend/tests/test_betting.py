from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import Bet, Event, User, utcnow
from app.services.betting import potential_return


def games(client):
    return client.get("/api/events").json()


def outcome(client, event_index=0, market="moneyline", side="away"):
    return next(o for o in games(client)[event_index]["outcomes"] if o["market"] == market and o["side"] == side)


def place(client, selection=None, stake="100.00", request_id=None):
    return client.post("/api/bets", json={"outcome_id": (selection or outcome(client))["id"], "stake": stake, "request_id": request_id or str(uuid4())})


def test_initial_account_and_seed_persist(environment):
    client, factory = environment
    user = client.get("/api/me").json()
    assert user["balance_cents"] == 1_000_000
    assert len(games(client)) == 6
    assert all(len(game["outcomes"]) == 6 for game in games(client))
    assert games(client)[0]["starts_at"].endswith(("Z", "+00:00"))
    assert client.cookies.get("sideline_session") == user["id"]
    assert client.get("/api/me").json() == user
    with factory() as db:
        assert db.get(User, user["id"]).balance_cents == 1_000_000


@pytest.mark.parametrize("american,stake,total", [(150, 10000, 25000), (-200, 10000, 15000), (-110, 10000, 19091), (100, 1, 2), (-200, 1, 2)])
def test_american_odds_and_cent_rounding(american, stake, total):
    assert potential_return(stake, american) == total


@pytest.mark.parametrize("stake", ["0", "-1", "0.001", "1.234", "NaN", "Infinity", "1000000.01", "nonsense"])
def test_invalid_stakes_are_rejected(client, stake):
    assert place(client, stake=stake).status_code == 422
    assert client.get("/api/me").json()["balance_cents"] == 1_000_000


def test_quote_and_placement_use_server_odds(client):
    pick = outcome(client)
    quote = client.post("/api/bets/quote", json={"outcome_id": pick["id"], "stake": "100"}).json()
    assert quote["potential_return_cents"] == potential_return(10000, pick["odds"])
    bet = place(client, pick).json()
    assert bet["potential_return_cents"] == quote["potential_return_cents"]
    assert bet["odds"] == pick["odds"]
    assert bet["status"] == "pending"
    assert client.get("/api/me").json()["balance_cents"] == 990_000
    assert len(client.get("/api/bets").json()) == 1


def test_insufficient_balance_and_exact_balance(client):
    assert place(client, stake="10000.01").status_code == 400
    assert place(client, stake="10000").status_code == 201
    assert client.get("/api/me").json()["balance_cents"] == 0
    assert place(client, stake="0.01").status_code == 400


@pytest.mark.parametrize("market,side,away,home,status", [
    ("moneyline", "away", 28, 21, "won"), ("moneyline", "home", 28, 21, "lost"),
    ("moneyline", "home", 21, 21, "push"), ("moneyline", "home", 10, 20, "won"),
    ("spread", "away", 24, 21, "won"), ("spread", "away", 23, 21, "lost"),
    ("spread", "home", 23, 21, "won"), ("spread", "home", 24, 21, "lost"),
    ("total", "over", 28, 21, "won"), ("total", "over", 24, 21, "lost"),
    ("total", "under", 24, 21, "won"), ("total", "under", 28, 21, "lost"),
])
def test_market_settlement(client, market, side, away, home, status):
    bet = place(client, outcome(client, market=market, side=side)).json()
    response = client.post(f"/api/simulation/events/{bet['event_id']}/settle", json={"away_score": away, "home_score": home})
    assert response.status_code == 200
    saved = client.get("/api/bets").json()[0]
    assert saved["status"] == status
    returned = bet["potential_return_cents"] if status == "won" else 10000 if status == "push" else 0
    assert saved["return_cents"] == returned
    assert saved["settled_at"] is not None
    assert client.get("/api/me").json()["balance_cents"] == 990_000 + returned


@pytest.mark.parametrize("market,side,away,home", [("spread", "away", 24, 21), ("spread", "home", 24, 21), ("total", "over", 24, 20), ("total", "under", 24, 20)])
def test_integer_line_pushes_refund(client, market, side, away, home):
    bet = place(client, outcome(client, event_index=1, market=market, side=side)).json()
    client.post(f"/api/simulation/events/{bet['event_id']}/settle", json={"away_score": away, "home_score": home})
    assert client.get("/api/bets").json()[0]["status"] == "push"
    assert client.get("/api/me").json()["balance_cents"] == 1_000_000


def test_duplicate_request_and_settlement_are_safe(client):
    request_id = str(uuid4())
    first = place(client, request_id=request_id).json()
    assert place(client, request_id=request_id).json()["id"] == first["id"]
    assert place(client, stake="101", request_id=request_id).status_code == 409
    url = f"/api/simulation/events/{first['event_id']}/settle"
    assert client.post(url, json={"away_score": 28, "home_score": 21}).status_code == 200
    balance = client.get("/api/me").json()["balance_cents"]
    assert client.post(url, json={"away_score": 0, "home_score": 0}).status_code == 409
    assert client.get("/api/me").json()["balance_cents"] == balance
    assert place(client).status_code == 409
    assert place(client, request_id=request_id).json()["id"] == first["id"]


def test_invalid_result_and_missing_selection(client):
    assert place(client, {"id": 9999}).status_code == 404
    for value in [-1, 101, 1.5, "21"]:
        assert client.post("/api/simulation/events/1/settle", json={"away_score": value, "home_score": 0}).status_code == 422
    assert client.post("/api/simulation/events/999/settle", json={"away_score": 21, "home_score": 0}).status_code == 404


def test_past_kickoff_blocks_quotes_and_wagers(environment):
    client, factory = environment
    with factory() as db:
        event = db.get(Event, 1)
        event.starts_at = utcnow() - timedelta(minutes=1)
        db.commit()
    assert place(client).status_code == 409
    assert client.post("/api/bets/quote", json={"outcome_id": 1, "stake": "100"}).status_code == 409


def test_accounts_are_isolated_and_same_cookie_restores_history(environment):
    client, factory = environment
    bet = place(client).json()
    with TestClient(app) as other:
        account = other.get("/api/me")
        assert account.json()["balance_cents"] == 1_000_000
        assert "HttpOnly" in account.headers["set-cookie"]
        assert "SameSite=strict" in account.headers["set-cookie"]
        assert other.get("/api/bets").json() == []
        other.cookies.set("sideline_session", client.cookies.get("sideline_session"))
        assert other.get("/api/bets").json()[0]["id"] == bet["id"]
        assert other.get("/api/me").json()["balance_cents"] == 990_000
    with factory() as db:
        assert db.scalar(select(Bet)).stake_cents == 10000


def test_concurrent_wagers_cannot_overdraw(client):
    picks = [outcome(client, event_index=i) for i in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda pick: place(client, pick, stake="7500"), picks))
    assert sorted(response.status_code for response in responses) == [201, 400]
    assert client.get("/api/me").json()["balance_cents"] == 250_000
    assert len(client.get("/api/bets").json()) == 1


def test_concurrent_identical_requests_charge_once(client):
    pick, request_id = outcome(client), str(uuid4())
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: place(client, pick, request_id=request_id), range(2)))
    assert all(response.status_code == 201 for response in responses)
    assert len({response.json()["id"] for response in responses}) == 1
    assert client.get("/api/me").json()["balance_cents"] == 990_000


def test_settlement_and_placement_share_one_transaction_boundary(client):
    pick = outcome(client)
    with ThreadPoolExecutor(max_workers=2) as pool:
        placement = pool.submit(place, client, pick)
        settlement = pool.submit(client.post, "/api/simulation/events/1/settle", json={"away_score": 28, "home_score": 21})
        placed, settled = placement.result(), settlement.result()
    assert settled.status_code == 200
    assert placed.status_code in (201, 409)
    bets = client.get("/api/bets").json()
    assert all(bet["status"] == "won" for bet in bets)
    expected = 1_000_000 + sum(bet["return_cents"] - bet["stake_cents"] for bet in bets)
    assert client.get("/api/me").json()["balance_cents"] == expected


def test_result_settles_all_accounts_and_independent_singles(client):
    first = place(client).json()
    with TestClient(app) as other:
        other.get("/api/me")
        second = place(other).json()
        third = place(other, outcome(other, market="total", side="under")).json()
        response = client.post("/api/simulation/events/1/settle", json={"away_score": 28, "home_score": 21})
        assert response.json() == {"event_id": 1, "settled_bets": 3, "won": 2, "lost": 1, "push": 0}
        assert client.get("/api/me").json()["balance_cents"] == 990_000 + first["potential_return_cents"]
        assert other.get("/api/me").json()["balance_cents"] == 980_000 + second["potential_return_cents"]
        assert {bet["id"] for bet in other.get("/api/bets").json()} == {second["id"], third["id"]}


def test_concurrent_settlement_credits_once(client):
    bet = place(client).json()
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: client.post("/api/simulation/events/1/settle", json={"away_score": 28, "home_score": 21}), range(2)))
    assert sorted(response.status_code for response in responses) == [200, 409]
    assert client.get("/api/me").json()["balance_cents"] == 990_000 + bet["potential_return_cents"]
