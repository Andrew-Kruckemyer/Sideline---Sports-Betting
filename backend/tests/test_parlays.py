from uuid import uuid4

from app.services.parlays import combined_price


def games(client):
    return client.get('/api/events').json()


def pick(client, index, market='moneyline', side='away'):
    return next(o for o in games(client)[index]['outcomes'] if o['market'] == market and o['side'] == side)


def payload(client, indices=(0, 1), stake='100.00', request_id=None):
    return {'legs': [{'outcome_id': p['id'], 'expected_odds': p['odds']} for p in (pick(client, i) for i in indices)],
            'stake': stake, 'request_id': request_id or str(uuid4())}


def place(client, body):
    return client.post('/api/parlays', json=body)


def settle(client, event_id, away, home):
    return client.post(f'/api/simulation/events/{event_id}/settle', json={'away_score': away, 'home_score': home})


def test_combined_decimal_payout_and_exact_balance(client):
    assert combined_price([150, -200], 10000) == (3.75, 37500)
    body = payload(client)
    quoted = client.post('/api/parlays/quote', json=body)
    assert quoted.status_code == 200
    saved = place(client, body)
    assert saved.status_code == 201, saved.text
    assert saved.json()['potential_return_cents'] == quoted.json()['potential_return_cents']
    assert client.get('/api/me').json()['balance_cents'] == 990000
    assert len(client.get('/api/parlays').json()) == 1
    assert place(client, body).json()['id'] == saved.json()['id']
    assert client.get('/api/me').json()['balance_cents'] == 990000


def test_parlay_limits_and_validation(client):
    one = payload(client, (0,))
    assert place(client, one).status_code == 422
    same_game = payload(client, (0, 0))
    same_game['legs'][1] = {'outcome_id': pick(client, 0, side='home')['id'], 'expected_odds': pick(client, 0, side='home')['odds']}
    assert place(client, same_game).status_code == 400
    stale = payload(client)
    stale['legs'][0]['expected_odds'] += 10
    assert place(client, stale).status_code == 409
    assert place(client, payload(client, stake='10000.01')).status_code == 400
    assert client.get('/api/me').json()['balance_cents'] == 1000000


def test_all_wins_credit_once_after_last_leg(client):
    saved = place(client, payload(client)).json()
    first, second = (leg['event_id'] for leg in saved['legs'])
    assert settle(client, first, 28, 20).status_code == 200
    assert client.get('/api/parlays').json()[0]['status'] == 'pending'
    assert client.get('/api/me').json()['balance_cents'] == 990000
    assert settle(client, second, 28, 20).status_code == 200
    final = client.get('/api/parlays').json()[0]
    assert final['status'] == 'won'
    assert final['return_cents'] == saved['potential_return_cents']
    assert client.get('/api/me').json()['balance_cents'] == 990000 + final['return_cents']
    assert settle(client, second, 0, 0).status_code == 409


def test_early_loss_and_push_reduction(client):
    saved = place(client, payload(client)).json()
    first, second = (leg['event_id'] for leg in saved['legs'])
    settle(client, first, 10, 20)
    assert client.get('/api/parlays').json()[0]['status'] == 'lost'
    settle(client, second, 28, 20)
    assert client.get('/api/me').json()['balance_cents'] == 990000
    assert [leg['status'] for leg in client.get('/api/parlays').json()[0]['legs']] == ['lost', 'won']


def test_cancelled_leg_drops_from_payout_and_all_void_refunds(environment):
    client, factory = environment
    saved = place(client, payload(client)).json()
    first, second = (leg['event_id'] for leg in saved['legs'])
    from app.services.betting import settle_event
    with factory() as db:
        settle_event(db, first, 0, 0, cancelled=True)
    partial = client.get('/api/parlays').json()[0]
    assert partial['status'] == 'pending'
    expected = combined_price([saved['legs'][1]['odds']], 10000)[1]
    assert partial['adjusted_return_cents'] == expected
    settle(client, second, 28, 20)
    assert client.get('/api/parlays').json()[0]['return_cents'] == expected

    second_parlay = place(client, payload(client, (2, 3))).json()
    with factory() as db:
        settle_event(db, second_parlay['legs'][0]['event_id'], 0, 0, cancelled=True)
    with factory() as db:
        settle_event(db, second_parlay['legs'][1]['event_id'], 0, 0, cancelled=True)
    voided = client.get('/api/parlays').json()[0]
    assert voided['status'] == 'push'
    assert voided['return_cents'] == 10000
