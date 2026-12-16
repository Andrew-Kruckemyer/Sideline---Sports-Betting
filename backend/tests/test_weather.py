from datetime import timedelta
from types import SimpleNamespace

from sqlalchemy import select

from app.models import EventContext, WeatherSnapshot, utcnow
from app.services.nfl import apply_games, parse_game
from app.services.weather import WeatherService, refresh_forecasts


def test_hourly_forecast_and_dome_skip():
    now = utcnow()
    game = SimpleNamespace(status='scheduled', roof='outdoors', stadium='MetLife Stadium',
                           starts_at=now + timedelta(hours=3))
    period_start = game.starts_at - timedelta(minutes=15)
    period_end = period_start + timedelta(hours=1)
    service = WeatherService()
    service.cache[game.stadium] = (now, 'https://api.weather.gov/gridpoints/OKX/30,46/forecast/hourly', [{
        'startTime': period_start.isoformat(), 'endTime': period_end.isoformat(),
        'temperature': 48, 'temperatureUnit': 'F', 'windSpeed': '7 to 12 mph',
        'probabilityOfPrecipitation': {'value': 30}, 'shortForecast': 'Cloudy'}])
    forecast = service.forecast(game, now)
    assert forecast['temperature_f'] == 48
    assert forecast['wind_mph'] == 12
    assert forecast['precipitation_pct'] == 30
    assert service.forecast(SimpleNamespace(**{**vars(game), 'roof': 'dome'}), now) is None


def test_weather_snapshots_are_append_only_and_current_context_updates(environment, monkeypatch):
    _, factory = environment
    now = utcnow()
    kickoff = (now + timedelta(days=2)).astimezone(__import__('zoneinfo').ZoneInfo('America/New_York'))
    row = {'game_id': f'{kickoff.year}_10_WAS_NYG', 'season': str(kickoff.year), 'game_type': 'REG', 'week': '10',
           'gameday': kickoff.date().isoformat(), 'gametime': kickoff.strftime('%H:%M'),
           'away_team': 'WAS', 'home_team': 'NYG', 'away_score': '', 'home_score': '',
           'roof': 'outdoors', 'stadium': 'MetLife Stadium', 'away_qb_name': 'Away QB', 'home_qb_name': 'Home QB'}
    game = parse_game(row, now)
    with factory() as db:
        apply_games(db, [game], now)
    service = WeatherService()
    forecast = {'fetched_at': now, 'forecast_for': game.starts_at.replace(minute=0, second=0, microsecond=0),
                'temperature_f': 42, 'wind_mph': 8, 'precipitation_pct': 10,
                'summary': 'Cloudy', 'source_url': 'https://api.weather.gov/example'}
    monkeypatch.setattr(service, 'forecast', lambda *_: forecast)
    refresh_forecasts(factory, [game], service, now)
    refresh_forecasts(factory, [game], service, now)
    with factory() as db:
        context = db.scalar(select(EventContext))
        assert context.home_qb_name == 'Home QB'
        assert context.weather_temp_f == 42
        assert len(db.scalars(select(WeatherSnapshot)).all()) == 1
    forecast = {**forecast, 'fetched_at': now + timedelta(hours=1), 'temperature_f': 39}
    refresh_forecasts(factory, [game], service, now)
    with factory() as db:
        assert db.scalar(select(EventContext)).weather_temp_f == 39
        assert len(db.scalars(select(WeatherSnapshot)).all()) == 2
