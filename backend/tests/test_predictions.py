from copy import deepcopy
from datetime import date, timedelta
import json
import random
import pytest
from app.predictions.data import read_csv, canonical
from app.predictions.model import build_dataset, extra_vector, fair_odds, injury_summary, offered_odds, predict, probability, save_artifact, train
from app.predictions.runtime import PredictionEngine

@pytest.fixture(scope='module')
def history():
    rng = random.Random(42); games, stats = [], []; teams = [f'T{i:02}' for i in range(32)]
    for season in range(2016, 2026):
        for week in range(1, 19):
            shuffled = rng.sample(teams, len(teams))
            for a, h in zip(shuffled[::2],shuffled[1::2]):
                gid = f'{season}_{week}_{a}_{h}'; away_score = rng.randrange(6,42); home_score = rng.randrange(6,42)
                games.append(dict(game_id=gid,season=str(season),game_type='REG',gameday=(date(season,8,1)+timedelta(days=week*7)).isoformat(),home_team=h,away_team=a,home_score=str(home_score),away_score=str(away_score),home_rest='7',away_rest='7',location='Home'))
                for team, score in [(a,away_score),(h,home_score)]:
                    stats.append(dict(game_id=gid,team=team,attempts='30',carries='25',sacks_suffered='2',passing_epa=str((score-23)/2),rushing_epa='1',passing_cpoe='2',passing_interceptions='1',fumbles_lost_total='0'))
    return games,stats

def test_fair_odds():
    assert fair_odds(.6) == -150 and fair_odds(.4) == 150 and fair_odds(.5) == -100
    for p in [0,1,float('nan'),-1]:
        with pytest.raises(ValueError): fair_odds(p)

def test_virtual_margin_changes_prices_without_changing_win_probability(history):
    assert (offered_odds(5 / 9), offered_odds(4 / 9)) == (-136, 115)
    assert (offered_odds(5 / 9, 0), offered_odds(4 / 9, 0)) == (-125, 125)
    for bad in [-0.01, .051, float('nan')]:
        with pytest.raises(ValueError): offered_odds(.5, bad)
    games, stats = history
    artifact = train(games, stats, date(2026, 11, 10))
    fair = predict(artifact, 'T01', 'T02', 2026, date(2026, 11, 15), overround=0)
    offered = predict(artifact, 'T01', 'T02', 2026, date(2026, 11, 15), overround=.04)
    assert fair['home_probability'] == offered['home_probability']
    assert fair['home_odds'] != offered['home_odds']


def test_injury_summary_qb_change_and_missing_report_fallback():
    rows = [dict(season='2026', week='10', team='WAS', position='QB', report_status='Out'),
            dict(season='2026', week='10', team='WAS', position='WR', report_status='Questionable'),
            dict(season='2026', week='10', team='NYG', position='OL', report_status='Doubtful')]
    reports = injury_summary(rows)
    assert reports[(2026, 10, 'WSH')]['qb_out'] == 1
    assert extra_vector(reports[(2026, 10, 'WSH')], reports[(2026, 10, 'NYG')], 'new', 'same', 'old', 'same') == [.25, 1, 1, 1]
    hybrid = {'kind': 'hybrid', 'base': {'kind': 'elo'},
              'injury': {'kind': 'logistic', 'mean': [0] * 16, 'scale': [1] * 16,
                         'weights': [0] * 16, 'intercept': 0}}
    vector = [200, 1] + [0] * 14
    assert probability(hybrid, vector, injury_available=False) > .5
    assert probability(hybrid, vector, injury_available=True) == .5

def test_parser_rejects_html_and_aliases():
    with pytest.raises(ValueError): read_csv('<html>unavailable</html>',{'game_id'})
    assert canonical('WAS') == 'WSH' and canonical('LA') == 'LAR'

def test_current_game_outcome_and_stats_cannot_leak_into_its_features(history):
    games,stats = history; before,_,_ = build_dataset(games,stats,date(2026,11,10))
    changed_games,changed_stats = deepcopy(games),deepcopy(stats); target = changed_games[1000]['game_id']
    changed_games[1000]['home_score'] = '99'
    for row in changed_stats:
        if row['game_id'] == target: row['passing_epa'] = '9999'
    after,_,_ = build_dataset(changed_games,changed_stats,date(2026,11,10))
    i = next(i for i,s in enumerate(before) if s['game_id'] == target)
    assert before[i]['x'] == after[i]['x']
    assert all(a['x'] == b['x'] for a,b in zip(before,after) if a['date'] <= before[i]['date'])

def test_cutoff_excludes_future_and_same_date_results(history):
    games,stats = history; cutoff = date.fromisoformat(games[-1]['gameday'])
    samples,_,_ = build_dataset(games,stats,cutoff)
    assert all(s['date'] < cutoff.isoformat() for s in samples)

def test_training_report_and_reproducible_safe_json(history,tmp_path):
    games,stats = history; artifact = train(games,stats,date(2026,11,10))
    assert artifact['report']['test_season'] == 2025 and artifact['report']['validation_season'] == 2024
    assert sum(b['games'] for b in artifact['report']['calibration']) == artifact['report']['test']['games']
    save_artifact(artifact,tmp_path); restored = json.loads((tmp_path/'winner.json').read_text())
    p = predict(restored,'T01','T02',2026,date(2026,11,15))
    assert p and 0 < p['home_probability'] < 1 and p['away_probability'] + p['home_probability'] == 1
    assert predict(restored,'UNKNOWN','T02',2026,date(2026,11,15)) is None
    assert predict(restored,'T01','T02',2025,date(2025,1,1)) is None
    assert len(restored['features']) == 16
    assert probability(restored['model'],[0]*12) == probability(artifact['model'],[0]*12)

def test_market_prices_are_not_model_inputs(history):
    games,stats = history; before,_,_ = build_dataset(games,stats,date(2026,11,10))
    changed = [{**row,'home_moneyline':'-99999','away_moneyline':'99999','spread_line':'99','total_line':'999'} for row in games]
    after,_,_ = build_dataset(changed,stats,date(2026,11,10))
    assert before == after

def test_test_outcomes_do_not_change_model_selection(history):
    games,stats = history; original = train(games,stats,date(2026,11,10))
    changed = [{**row,'home_score':row['away_score'],'away_score':row['home_score']} if row['season']=='2025' else row for row in games]
    alternative = train(changed,stats,date(2026,11,10))
    assert original['report']['selected'] == alternative['report']['selected']
    assert original['report']['validation'] == alternative['report']['validation']

def test_missing_model_and_failed_refresh_are_explicit(tmp_path,monkeypatch):
    monkeypatch.setenv('NFL_DATA_DIR',str(tmp_path)); engine = PredictionEngine()
    assert engine.status()['state'] == 'unavailable'
    def fail(**_): raise RuntimeError('download failed')
    monkeypatch.setattr('app.predictions.runtime.run',fail); engine.refresh([])
    assert engine.status()['state'] == 'unavailable' and engine.error
