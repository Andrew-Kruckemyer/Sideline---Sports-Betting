from dataclasses import replace
from datetime import timedelta
from uuid import uuid4
import httpx
import pytest
from sqlalchemy import func, select
from app.main import app
from app.models import BetModelSnapshot, Event, EventFeed, Outcome, utcnow
from app.services import nfl

class TestPredictor:
    __test__ = False
    def __init__(self, p=.6): self.p = p
    def predict(self, game):
        from app.predictions.model import fair_odds
        return {'home_probability': self.p, 'home_odds': fair_odds(self.p), 'away_odds': fair_odds(1-self.p), 'model_version': f'test-{self.p}', 'data_through': (utcnow().date()-timedelta(days=1)).isoformat(), 'stats_through': (utcnow().date()-timedelta(days=1)).isoformat()}
    def refresh(self, rows): pass
    def status(self): return {'state': 'ready'}

def payload():
    future = (utcnow()+timedelta(days=2)).astimezone(nfl.ZoneInfo('America/New_York'))
    return {'game_id': f'{future.year}_10_DET_CHI', 'season': str(future.year), 'game_type': 'REG', 'week': '10', 'gameday': future.date().isoformat(), 'gametime': '13:00', 'away_team': 'DET', 'home_team': 'CHI', 'away_score': '', 'home_score': '', 'home_rest': '7', 'away_rest': '7', 'location': 'Home', 'espn': '401234567'}

def save(factory, game, now=None, predictor=None):
    with factory() as db:
        nfl.apply_games(db, [game], now or utcnow(), predictor or TestPredictor())
        return db.scalar(select(EventFeed).where(EventFeed.external_id == game.external_id)).event_id

def wager(client, factory, event_id):
    with factory() as db:
        pick = db.scalar(select(Outcome).where(Outcome.event_id == event_id, Outcome.side == 'away'))
        pick_id, price = pick.id, pick.odds
    response = client.post('/api/bets', json={'outcome_id': pick_id, 'stake': '100', 'request_id': str(uuid4()), 'expected_odds': price})
    assert response.status_code == 201, response.text
    return response.json()

def test_parse_published_result_and_eastern_timezone():
    row = payload(); game = nfl.parse_game(row, utcnow())
    assert game.status == 'scheduled' and game.away_abbr == 'DET'
    assert game.external_id.startswith('nflverse:') and game.week.label == 'Week 10'
    row.update(gameday='2026-11-09', gametime='20:15', away_score='23', home_score='6')
    game = nfl.parse_game(row, utcnow())
    assert game.status == 'final' and game.away_score == 23
    assert game.starts_at.hour == 1 and game.starts_at.day == 10

@pytest.mark.parametrize('away,home', [('21',''), ('','21'), ('NaN','10'), ('-1','0'), ('1.5','2'), ('101','0')])
def test_bad_scores_fail_closed(away, home):
    row = payload(); row.update(away_score=away, home_score=home)
    with pytest.raises(ValueError): nfl.parse_game(row, utcnow())

def test_tbd_and_past_kickoff_without_result_are_unavailable():
    row = payload(); row['gametime'] = ''
    assert nfl.parse_game(row, utcnow()).status == 'unavailable'
    row.update(gameday='2020-01-01', gametime='13:00')
    game = nfl.parse_game(row, utcnow())
    assert game.status == 'unavailable' and game.home_score is None

def test_neutral_and_franchise_aliases():
    row = payload(); row.update(home_team='WAS', away_team='LA', location='Neutral')
    game = nfl.parse_game(row, utcnow())
    assert game.neutral_site and game.home_abbr == 'WSH' and game.away_abbr == 'LAR'

def test_import_idempotent_model_prices_and_demo_preserved(environment):
    client, factory = environment
    before = client.get('/api/events').json(); game = nfl.parse_game(payload(), utcnow())
    event_id = save(factory, game)
    assert save(factory, game) == event_id
    assert client.get('/api/events').json() == before
    app.state.nfl_feed.mode = 'live'; actual = client.get('/api/events').json()
    assert len(actual) == 1 and actual[0]['source'] == 'nflverse'
    assert actual[0]['prediction']['home_probability'] == .6
    assert {o['odds'] for o in actual[0]['outcomes']} == {-150, 150}
    assert client.post(f'/api/simulation/events/{event_id}/settle', json={'away_score': 28,'home_score': 21}).status_code == 409

def test_no_model_means_no_filler_and_no_betting(environment):
    _, factory = environment
    with factory() as db:
        nfl.apply_games(db, [nfl.parse_game(payload(), utcnow())], utcnow())
        game = db.scalar(select(Event).where(Event.feed.has()))
        assert game.prediction is None and game.outcomes == []

def test_migration_reuses_legacy_event_and_preserves_bets(environment):
    client, factory = environment; game = nfl.parse_game(payload(), utcnow())
    event_id = save(factory, game); bet = wager(client, factory, event_id)
    with factory() as db:
        db.get(EventFeed, event_id).external_id = '401234567'; db.commit()
    assert save(factory, game) == event_id
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(EventFeed)) == 1
        assert db.get(EventFeed, event_id).external_id == game.external_id
    assert client.get('/api/bets').json()[0]['id'] == bet['id']

def test_retired_unmatched_feed_refunds_pending_stakes(environment):
    client, factory = environment; game = nfl.parse_game(payload(), utcnow())
    event_id = save(factory, game); wager(client, factory, event_id)
    with factory() as db:
        db.get(EventFeed, event_id).external_id = 'unmatched-old-provider'; db.commit()
        nfl.retire_legacy(db); nfl.retire_legacy(db)
    assert client.get('/api/me').json()['balance_cents'] == 1_000_000
    assert client.get('/api/bets').json()[0]['status'] == 'push'

def test_kickoff_closes_and_final_pays_once(environment):
    client, factory = environment; game = nfl.parse_game(payload(), utcnow())
    event_id = save(factory, game); bet = wager(client, factory, event_id)
    save(factory, replace(game, status='unavailable', starts_at=utcnow()-timedelta(minutes=1)))
    assert client.post('/api/bets/quote',json={'outcome_id':bet['outcome_id'],'stake':'100'}).status_code == 409
    save(factory, replace(game, status='final', away_score=28, home_score=21))
    save(factory, replace(game, status='final', away_score=0, home_score=21))
    assert client.get('/api/me').json()['balance_cents'] == 990_000 + bet['potential_return_cents']
    assert client.get('/api/bets').json()[0]['event']['away_score'] == 28

def test_stale_feed_and_odds_change_rejected_without_charge(environment):
    client, factory = environment; game = nfl.parse_game(payload(), utcnow())
    event_id = save(factory, game); bet = wager(client, factory, event_id)
    save(factory, game, utcnow()-timedelta(minutes=16))
    assert client.post('/api/bets/quote',json={'outcome_id':bet['outcome_id'],'stake':'100'}).status_code == 409
    save(factory, game, predictor=TestPredictor(.7))
    assert client.post('/api/bets',json={'outcome_id':bet['outcome_id'],'stake':'100','expected_odds':bet['odds'],'request_id':str(uuid4())}).status_code == 409
    assert client.get('/api/me').json()['balance_cents'] == 990_000
    with factory() as db:
        snapshot = db.get(BetModelSnapshot, bet['id'])
        assert snapshot.model_version == 'test-0.6' and snapshot.probability == .4
    assert client.get('/api/bets').json()[0]['odds'] == bet['odds']

def test_worker_failure_preserves_history_then_recovers(environment, monkeypatch):
    client, factory = environment; row = payload()
    worker = nfl.NFLFeed(factory, 'live'); worker.predictor = TestPredictor()
    monkeypatch.setattr(nfl, 'schedules', lambda **_: [row]); worker.sync()
    assert worker.status()['state'] == 'ready'
    last = worker.last_success; event_id = save(factory, nfl.parse_game(row, utcnow())); wager(client, factory, event_id)
    def fail(**_): raise httpx.ReadTimeout('timeout')
    monkeypatch.setattr(nfl, 'schedules', fail); worker.sync()
    assert worker.status()['state'] == 'delayed' and worker.last_success == last
    assert client.get('/api/bets').json()[0]['status'] == 'pending'
    row.update(home_score='21',away_score='21')
    monkeypatch.setattr(nfl, 'schedules', lambda **_: [row]); worker.sync()
    assert worker.status()['state'] == 'ready' and client.get('/api/me').json()['balance_cents'] == 1_000_000

def test_invalid_data_mode(monkeypatch):
    monkeypatch.setenv('NFL_DATA_MODE','typo')
    with pytest.raises(ValueError): nfl.data_mode()
