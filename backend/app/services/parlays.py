"""Cross-game parlays: exact decimal multipliers, immutable legs, atomic debits/credits."""
from decimal import Decimal, ROUND_HALF_UP, localcontext

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import Event, Outcome, Parlay, ParlayLeg, User, utcnow
from ..schemas import ParlayWagerIn, PlaceParlayIn
from .betting import is_offer_open, result_for

MAX_RETURN_CENTS = 100_000_000  # $1,000,000 total virtual return, disclosed in the slip.


def decimal_multiplier(odds: int) -> Decimal:
    if -100 < odds < 100:
        raise ValueError("Invalid American odds")
    return Decimal(1) + (Decimal(odds) / 100 if odds > 0 else Decimal(100) / abs(odds))


def combined_price(prices: list[int], stake_cents: int) -> tuple[Decimal, int]:
    with localcontext() as context:
        context.prec = 50
        multiplier = Decimal(1)
        for price in prices:
            multiplier *= decimal_multiplier(price)
        returned = int((stake_cents * multiplier).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        return multiplier, returned


def american_price(multiplier: Decimal) -> int:
    if multiplier <= 1:
        raise ValueError("Combined multiplier must exceed one")
    price = (multiplier - 1) * 100 if multiplier >= 2 else -100 / (multiplier - 1)
    return int(price.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def selections(db: Session, wager: ParlayWagerIn) -> list[Outcome]:
    ids = [leg.outcome_id for leg in wager.legs]
    if len(set(ids)) != len(ids):
        raise HTTPException(400, "A selection can appear only once in a parlay.")
    outcomes = {o.id: o for o in db.scalars(select(Outcome).where(Outcome.id.in_(ids)))}
    if len(outcomes) != len(ids):
        raise HTTPException(404, "One or more selections no longer exist.")
    ordered = [outcomes[item] for item in ids]
    if len({o.event_id for o in ordered}) != len(ordered):
        raise HTTPException(400, "Choose one selection per game. Same-game parlays are not supported.")
    return ordered


def validate_prices(outcomes: list[Outcome], wager: ParlayWagerIn):
    for outcome, leg in zip(outcomes, wager.legs):
        if not is_offer_open(outcome):
            raise HTTPException(409, f"{outcome.event.away_abbr} @ {outcome.event.home_abbr} is closed or awaiting fresh data.")
        if outcome.odds != leg.expected_odds:
            raise HTTPException(409, "A parlay price changed. Remove the affected pick and add it again.")


def quote_parlay(db: Session, wager: ParlayWagerIn) -> dict:
    outcomes = selections(db, wager)
    validate_prices(outcomes, wager)
    return quote_for(outcomes, wager)


def quote_for(outcomes: list[Outcome], wager: ParlayWagerIn) -> dict:
    stake = int(wager.stake * 100)
    multiplier, returned = combined_price([o.odds for o in outcomes], stake)
    if returned > MAX_RETURN_CENTS:
        raise HTTPException(400, "Maximum parlay total return is $1,000,000. Reduce the wager or remove a leg.")
    return {"stake_cents": stake, "profit_cents": returned - stake,
            "potential_return_cents": returned, "decimal_odds": multiplier,
            "odds": american_price(multiplier), "legs_count": len(outcomes)}


def previous_parlay(db: Session, user_id: str, wager: PlaceParlayIn) -> Parlay | None:
    parlay = db.scalar(select(Parlay).where(Parlay.user_id == user_id, Parlay.request_id == str(wager.request_id)))
    if parlay and (parlay.stake_cents != int(wager.stake * 100) or
                   sorted(leg.outcome_id for leg in parlay.legs) != sorted(leg.outcome_id for leg in wager.legs)):
        raise HTTPException(409, "This request ID was already used for a different parlay.")
    return parlay


def place_parlay(db: Session, user: User, wager: PlaceParlayIn) -> Parlay:
    previous = previous_parlay(db, user.id, wager)
    if previous:
        return previous
    outcomes = selections(db, wager)
    # Lock all events in a stable order before touching the account. Shares the feed/settlement lock.
    for event_id in sorted(o.event_id for o in outcomes):
        locked = db.execute(update(Event).where(Event.id == event_id, Event.status == "scheduled", Event.starts_at > utcnow())
                            .values(status="scheduled").execution_options(synchronize_session=False))
        if locked.rowcount != 1:
            db.rollback()
            raise HTTPException(409, "One of these games has closed for betting.")
    previous = previous_parlay(db, user.id, wager)
    if previous:
        db.rollback()
        return previous
    for outcome in outcomes:
        db.refresh(outcome)
        db.refresh(outcome.event)
        db.expire(outcome.event, ["feed", "prediction", "moneyline"])
    try:
        validate_prices(outcomes, wager)
        quoted = quote_for(outcomes, wager)
    except HTTPException:
        db.rollback()
        raise
    stake = quoted["stake_cents"]
    debited = db.execute(update(User).where(User.id == user.id, User.balance_cents >= stake)
                         .values(balance_cents=User.balance_cents - stake))
    if debited.rowcount != 1:
        db.rollback()
        raise HTTPException(400, "Your virtual balance is too low for this parlay.")
    parlay = Parlay(user_id=user.id, request_id=str(wager.request_id), stake_cents=stake,
                    decimal_odds=quoted["decimal_odds"], potential_return_cents=quoted["potential_return_cents"],
                    adjusted_return_cents=quoted["potential_return_cents"])
    for position, outcome in enumerate(outcomes):
        prediction = outcome.event.prediction
        parlay.legs.append(ParlayLeg(position=position, event_id=outcome.event_id, outcome_id=outcome.id,
                                    market=outcome.market, side=outcome.side, label=outcome.label, line=outcome.line,
                                    odds=outcome.odds, model_version=prediction.model_version if prediction else None,
                                    probability=(prediction.home_probability if outcome.side == "home" else 1 - prediction.home_probability) if prediction and outcome.market == "moneyline" else None,
                                    data_through=prediction.data_through if prediction else None))
    db.add(parlay)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        previous = previous_parlay(db, user.id, wager)
        if previous:
            return previous
        raise
    db.refresh(parlay)
    return parlay


def grade_parlays(db: Session, event_id: int, away: int, home: int, cancelled: bool,
                 credits: dict[str, int]) -> tuple[dict[str, int], int]:
    """Called inside the event transaction. Parent lock serializes different legs finishing together."""
    ids = db.scalars(select(ParlayLeg.parlay_id).where(ParlayLeg.event_id == event_id, ParlayLeg.status == "pending")
                     .distinct().order_by(ParlayLeg.parlay_id)).all()
    counts = {"won": 0, "lost": 0, "push": 0}
    graded = 0
    for parlay_id in ids:
        db.execute(update(Parlay).where(Parlay.id == parlay_id).values(status=Parlay.status)
                   .execution_options(synchronize_session=False))
        parlay = db.scalar(select(Parlay).where(Parlay.id == parlay_id).execution_options(populate_existing=True))
        for leg in parlay.legs:
            if leg.event_id == event_id and leg.status == "pending":
                leg.status = "push" if cancelled else result_for(leg, away, home)
                leg.settled_at = utcnow()
                graded += 1
        # Continue grading later legs after an early loss, but never credit a terminal wager again.
        if parlay.status != "pending":
            continue
        statuses = [leg.status for leg in parlay.legs]
        if "lost" in statuses:
            parlay.status, parlay.adjusted_return_cents = "lost", 0
        else:
            prices = [leg.odds for leg in parlay.legs if leg.status != "push"]
            _, adjusted = combined_price(prices, parlay.stake_cents)
            parlay.adjusted_return_cents = adjusted
            if "pending" not in statuses:
                parlay.status = "won" if prices else "push"
                parlay.return_cents = adjusted
                credits[parlay.user_id] = credits.get(parlay.user_id, 0) + adjusted
        if parlay.status != "pending":
            parlay.settled_at = utcnow()
            counts[parlay.status] += 1
    return counts, graded
