"""Open-data NWS pregame forecasts. Archived observations are not model inputs."""
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select

from ..models import EventContext, EventFeed, WeatherSnapshot, utcnow

logger = logging.getLogger(__name__)
# Stadium coordinates from Wikidata (CC0), keyed by the published schedule's venue name.
# International and unknown venues have no NWS forecast.
STADIUMS = {
    'Acrisure Stadium': (40.446667, -80.015833),
    'Bank of America Stadium': (35.225833, -80.852778),
    'Empower Field at Mile High': (39.743457, -105.013198),
    'EverBank Stadium': (30.323889, -81.637500),
    'GEHA Field at Arrowhead Stadium': (39.048889, -94.483889),
    'Gillette Stadium': (42.090944, -71.264344),
    'Hard Rock Stadium': (25.958056, -80.238889),
    'Highmark Stadium': (42.772972, -78.792194),
    'Huntington Bank Field': (41.506111, -81.699444),
    'Lambeau Field': (44.501389, -88.062222),
    "Levi's Stadium": (37.403400, -121.970000),
    'Lincoln Financial Field': (39.900833, -75.167500),
    'Lumen Field': (47.595278, -122.331667),
    'M&T Bank Stadium': (39.278056, -76.622778),
    'MetLife Stadium': (40.813611, -74.074444),
    'Nissan Stadium': (36.166388, -86.771389),
    'Northwest Stadium': (38.907778, -76.864444),
    'Paycor Stadium': (39.095444, -84.516039),
    'Raymond James Stadium': (27.975833, -82.503333),
    'Soldier Field': (41.862500, -87.616667),
}
HEADERS = {'User-Agent': 'SidelinePortfolio/0.4 (virtual sportsbook)', 'Accept': 'application/geo+json'}


class WeatherService:
    def __init__(self):
        self.cache: dict[str, tuple[datetime, str, list[dict]]] = {}

    def forecast(self, game, now: datetime | None = None) -> dict | None:
        now = now or utcnow()
        if (game.status != 'scheduled' or game.roof != 'outdoors' or game.stadium not in STADIUMS
                or not now < game.starts_at <= now + timedelta(days=7)):
            return None
        cached = self.cache.get(game.stadium)
        if cached and now - cached[0] < timedelta(minutes=60):
            fetched_at, url, periods = cached
        else:
            lat, lon = STADIUMS[game.stadium]
            with httpx.Client(timeout=12, headers=HEADERS, follow_redirects=True) as client:
                points = client.get(f'https://api.weather.gov/points/{lat},{lon}')
                points.raise_for_status()
                url = points.json()['properties']['forecastHourly']
                response = client.get(url)
                response.raise_for_status()
                periods = response.json()['properties']['periods']
            fetched_at = now
            self.cache[game.stadium] = (fetched_at, url, periods)
        for period in periods:
            start = datetime.fromisoformat(period['startTime'])
            end = datetime.fromisoformat(period['endTime'])
            if start <= game.starts_at < end:
                temperature = int(period['temperature'])
                if period.get('temperatureUnit') == 'C':
                    temperature = round(temperature * 9 / 5 + 32)
                wind = [int(part) for part in re.findall(r'\d+', period.get('windSpeed') or '')]
                return {'fetched_at': fetched_at, 'forecast_for': start.astimezone(timezone.utc),
                        'temperature_f': temperature, 'wind_mph': max(wind, default=0),
                        'precipitation_pct': period.get('probabilityOfPrecipitation', {}).get('value'),
                        'summary': (period.get('shortForecast') or 'Forecast available')[:100],
                        'source_url': url}
        return None


def refresh_forecasts(factory, games: list, service: WeatherService, now: datetime):
    eligible = [game for game in games if game.status == 'scheduled' and game.roof == 'outdoors'
                and game.stadium in STADIUMS and now < game.starts_at <= now + timedelta(days=7)]
    def fetch(game):
        try:
            return game, service.forecast(game, now)
        except (httpx.HTTPError, KeyError, ValueError, TypeError):
            logger.warning('NWS forecast unavailable for %s', game.stadium, exc_info=True)
            return game, None
    with ThreadPoolExecutor(max_workers=3) as pool:
        forecasts = list(pool.map(fetch, eligible))
    if not forecasts:
        return
    with factory() as db:
        for game, forecast in forecasts:
            if not forecast:
                continue
            feed = db.scalar(select(EventFeed).where(EventFeed.external_id == game.external_id))
            if not feed or feed.event.status != 'scheduled':
                continue
            context = feed.event.context
            if context is None:
                context = EventContext(event_id=feed.event_id)
                db.add(context)
            prior = context.weather_fetched_at
            if prior and (prior.replace(tzinfo=timezone.utc) if prior.tzinfo is None else prior) == forecast['fetched_at']:
                continue
            context.weather_temp_f = forecast['temperature_f']
            context.weather_wind_mph = forecast['wind_mph']
            context.weather_precip_pct = forecast['precipitation_pct']
            context.weather_summary = forecast['summary']
            context.weather_fetched_at = forecast['fetched_at']
            context.weather_forecast_for = forecast['forecast_for']
            db.add(WeatherSnapshot(event_id=feed.event_id, **forecast))
        db.commit()
