"""Fictional fixtures. Replace this provider when integrating a sports API."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Event, Outcome


def seed_events(db: Session):
    if db.scalar(select(Event.id).where(~Event.feed.has()).limit(1)) is not None:
        return
    now = datetime.now(timezone.utc)
    # Always seed a future Sunday; persisted fixtures never silently reset.
    start = (now + timedelta(days=(6 - now.weekday()) % 7 or 7)).replace(hour=17, minute=0, second=0, microsecond=0)
    fixtures = [
        ("Buffalo Bills", "BUF", "#3978f6", "Kansas City Chiefs", "KC", "#ef4f61", -2.5, 48.5, -145, 125),
        ("Green Bay Packers", "GB", "#3aaf87", "Chicago Bears", "CHI", "#ef893e", -3, 44, -155, 135),
        ("Dallas Cowboys", "DAL", "#72a4d6", "Philadelphia Eagles", "PHI", "#3aaf9e", 4.5, 47.5, 180, -210),
        ("Baltimore Ravens", "BAL", "#a18bf6", "Cincinnati Bengals", "CIN", "#f18c43", -3.5, 49.5, -175, 150),
        ("San Francisco 49ers", "SF", "#ef5964", "Seattle Seahawks", "SEA", "#95cc48", -6, 43.5, -250, 205),
        ("Detroit Lions", "DET", "#45a9e4", "Minnesota Vikings", "MIN", "#b18cf0", -1.5, 46, -120, 100),
    ]
    for i, (away, aa, ac, home, ha, hc, spread, total, ao, ho) in enumerate(fixtures):
        event = Event(away_team=away, away_abbr=aa, away_color=ac, home_team=home, home_abbr=ha,
                      home_color=hc, starts_at=start + timedelta(hours=(i // 2) * 3))
        event.outcomes = [
            Outcome(market="moneyline", side="away", label=away, odds=ao),
            Outcome(market="moneyline", side="home", label=home, odds=ho),
            Outcome(market="spread", side="away", label=f"{away} {spread:+g}", line=Decimal(str(spread)), odds=-110),
            Outcome(market="spread", side="home", label=f"{home} {-spread:+g}", line=Decimal(str(-spread)), odds=-110),
            Outcome(market="total", side="over", label=f"Over {total:g}", line=Decimal(str(total)), odds=-110),
            Outcome(market="total", side="under", label=f"Under {total:g}", line=Decimal(str(total)), odds=-110),
        ]
        db.add(event)
    db.commit()
