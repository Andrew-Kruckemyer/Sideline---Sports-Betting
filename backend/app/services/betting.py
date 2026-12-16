"""All authoritative money, placement, and settlement rules live here."""
from datetime import timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import Bet, BetModelSnapshot, Event, Outcome, User, utcnow
from ..schemas import PlaceBetIn, WagerIn


def potential_return(stake_cents: int, odds: int) -> int:
    if -100 < odds < 100:
        raise ValueError("American odds must be <= -100 or >= +100")
    multiplier = Decimal(odds) / 100 if odds > 0 else Decimal(100) / abs(odds)
    profit = (stake_cents * multiplier).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return stake_cents + int(profit)


def is_open(event: Event) -> bool:
    starts = event.starts_at.replace(tzinfo=timezone.utc) if event.starts_at.tzinfo is None else event.starts_at
    if event.feed:
        if event.source != "nflverse" or event.prediction is None:
            return False
        if event.prediction.data_through < (utcnow().date() - timedelta(days=14)).isoformat():
            return False
        synced = event.feed.synced_at
        synced = synced.replace(tzinfo=timezone.utc) if synced.tzinfo is None else synced
        if synced < utcnow() - timedelta(minutes=15):
            return False
    return event.status == "scheduled" and starts > utcnow()


def quote(db: Session, wager: WagerIn) -> dict:
    outcome = db.get(Outcome, wager.outcome_id)
    if outcome is None:
        raise HTTPException(404, "Selection not found.")
    if not is_open(outcome.event):
        raise HTTPException(409, "This game is closed for betting.")
    if wager.expected_odds is not None and wager.expected_odds != outcome.odds:
        raise HTTPException(409, "Odds changed. Remove this pick and add it again to review the new price.")
    stake = int(wager.stake * 100)
    total = potential_return(stake, outcome.odds)
    return {"stake_cents": stake, "profit_cents": total - stake, "potential_return_cents": total, "odds": outcome.odds}


def existing_bet(db: Session, user_id: str, wager: PlaceBetIn) -> Bet | None:
    bet = db.scalar(select(Bet).where(Bet.user_id == user_id, Bet.request_id == str(wager.request_id)))
    if bet and (bet.outcome_id != wager.outcome_id or bet.stake_cents != int(wager.stake * 100)):
        raise HTTPException(409, "This request ID was already used for a different wager.")
    return bet


def place_bet(db: Session, user: User, wager: PlaceBetIn) -> Bet:
    previous = existing_bet(db, user.id, wager)
    if previous:
        return previous
    outcome = db.get(Outcome, wager.outcome_id)
    if not outcome:
        raise HTTPException(404, "Selection not found.")
    if not is_open(outcome.event):
        raise HTTPException(409, "This game is closed for betting or awaiting a fresh score update.")
    # The event write serializes placement with settlement on SQLite and PostgreSQL.
    locked = db.execute(update(Event).where(
        Event.id == outcome.event_id, Event.status == "scheduled", Event.starts_at > utcnow(),
    ).values(status="scheduled").execution_options(synchronize_session=False))
    if locked.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "This game is closed for betting.")
    # Read the feed metadata again after acquiring the game lock.
    db.refresh(outcome.event)
    if not is_open(outcome.event):
        db.rollback()
        raise HTTPException(409, "This game is awaiting a fresh score update.")
    # A concurrent retry may have committed while this request waited for the lock.
    previous = existing_bet(db, user.id, wager)
    if previous:
        db.rollback()
        return previous
    # Model refresh shares the event lock; refresh the selection before accepting a price.
    db.refresh(outcome)
    if outcome.event.feed and wager.expected_odds != outcome.odds:
        db.rollback()
        raise HTTPException(409, "Odds changed or were not confirmed. Remove this pick and add it again.")
    stake = int(wager.stake * 100)
    debited = db.execute(update(User).where(User.id == user.id, User.balance_cents >= stake)
                         .values(balance_cents=User.balance_cents - stake))
    if debited.rowcount != 1:
        db.rollback()
        raise HTTPException(400, "Your virtual balance is too low for this wager.")
    bet = Bet(user_id=user.id, event_id=outcome.event_id, outcome_id=outcome.id,
              request_id=str(wager.request_id), market=outcome.market, side=outcome.side,
              label=outcome.label, line=outcome.line, odds=outcome.odds, stake_cents=stake,
              potential_return_cents=potential_return(stake, outcome.odds))
    db.add(bet)
    try:
        db.flush()
        prediction = outcome.event.prediction
        if prediction:
            db.add(BetModelSnapshot(bet_id=bet.id, model_version=prediction.model_version,
                                   probability=prediction.home_probability if outcome.side == "home" else 1 - prediction.home_probability,
                                   data_through=prediction.data_through))
        db.commit()
    except IntegrityError:
        db.rollback()
        previous = existing_bet(db, user.id, wager)
        if previous:
            return previous
        raise
    db.refresh(bet)
    return bet


def result_for(bet: Bet, away: int, home: int) -> str:
    if bet.market == "moneyline":
        margin = away - home if bet.side == "away" else home - away
    elif bet.market == "spread":
        margin = (away - home if bet.side == "away" else home - away) + bet.line
    elif bet.market == "total":
        margin = Decimal(away + home) - bet.line
        if bet.side == "under":
            margin = -margin
    else:
        raise ValueError(f"Unsupported market: {bet.market}")
    return "won" if margin > 0 else "lost" if margin < 0 else "push"


def settle_event(db: Session, event_id: int, away: int, home: int, *, commit: bool = True, cancelled: bool = False) -> dict:
    # Only one request can transition this event. All credits commit with the result.
    updated = db.execute(update(Event).where(Event.id == event_id, Event.status.in_(["scheduled", "live", "postponed", "suspended", "unavailable"]))
                         .values(status="cancelled" if cancelled else "final",
                                 away_score=None if cancelled else away, home_score=None if cancelled else home))
    if updated.rowcount != 1:
        db.rollback()
        if db.get(Event, event_id) is None:
            raise HTTPException(404, "Game not found.")
        raise HTTPException(409, "This game has already been settled.")
    bets = db.scalars(select(Bet).where(Bet.event_id == event_id, Bet.status == "pending")).all()
    counts = {"won": 0, "lost": 0, "push": 0}
    credits: dict[str, int] = {}
    for bet in bets:
        # A cancelled game refunds every pending stake, using the existing push status.
        bet.status = "push" if cancelled else result_for(bet, away, home)
        bet.return_cents = bet.potential_return_cents if bet.status == "won" else bet.stake_cents if bet.status == "push" else 0
        bet.settled_at = utcnow()
        counts[bet.status] += 1
        if bet.return_cents:
            credits[bet.user_id] = credits.get(bet.user_id, 0) + bet.return_cents
    from .parlays import grade_parlays
    parlay_counts, legs_graded = grade_parlays(db, event_id, away, home, cancelled, credits)
    for status, count in parlay_counts.items():
        counts[status] += count
    # Consistent user lock order also avoids cross-game settlement deadlocks in PostgreSQL.
    for user_id in sorted(credits):
        db.execute(update(User).where(User.id == user_id)
                   .values(balance_cents=User.balance_cents + credits[user_id]))
    if commit:
        db.commit()
    result = {"event_id": event_id, "settled_bets": len(bets) + sum(parlay_counts.values()), **counts}
    if legs_graded:
        result["parlay_legs_graded"] = legs_graded
    return result
