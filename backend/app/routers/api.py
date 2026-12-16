from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_user
from ..models import Bet, Event, EventFeed, Parlay, User
from ..schemas import BetOut, EventOut, PlaceBetIn, PlaceParlayIn, ParlayOut, ParlayQuoteOut, ParlayWagerIn, QuoteOut, ScoreIn, UserOut, WagerIn
from ..services.betting import place_bet, quote, settle_event
from ..services.parlays import place_parlay, quote_parlay

router = APIRouter(prefix="/api")


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_user)):
    return user


@router.get("/events", response_model=list[EventOut])
def events(request: Request, db: Session = Depends(get_db)):
    live = request.app.state.nfl_feed.mode == "live"
    query = select(Event).where(Event.feed.has(EventFeed.external_id.like("nflverse:%")) if live else ~Event.feed.has())
    return db.scalars(query.order_by(Event.starts_at, Event.id)).all()


@router.get("/feed")
def feed_status(request: Request):
    return request.app.state.nfl_feed.status()


@router.get("/model")
def model_status(request: Request):
    return request.app.state.nfl_feed.predictor.status()


@router.post("/bets/quote", response_model=QuoteOut)
def quote_bet(wager: WagerIn, db: Session = Depends(get_db)):
    return quote(db, wager)


@router.post("/bets", response_model=BetOut, status_code=201)
def create_bet(wager: PlaceBetIn, user: User = Depends(get_user), db: Session = Depends(get_db)):
    return place_bet(db, user, wager)


@router.get("/bets", response_model=list[BetOut])
def list_bets(user: User = Depends(get_user), db: Session = Depends(get_db)):
    return db.scalars(select(Bet).where(Bet.user_id == user.id).order_by(Bet.created_at.desc(), Bet.id.desc())).all()


@router.post("/parlays/quote", response_model=ParlayQuoteOut)
def quote_parlay_route(wager: ParlayWagerIn, db: Session = Depends(get_db)):
    return quote_parlay(db, wager)


@router.post("/parlays", response_model=ParlayOut, status_code=201)
def create_parlay(wager: PlaceParlayIn, user: User = Depends(get_user), db: Session = Depends(get_db)):
    return place_parlay(db, user, wager)


@router.get("/parlays", response_model=list[ParlayOut])
def list_parlays(user: User = Depends(get_user), db: Session = Depends(get_db)):
    return db.scalars(select(Parlay).where(Parlay.user_id == user.id).order_by(Parlay.created_at.desc(), Parlay.id.desc())).all()


@router.post("/simulation/events/{event_id}/settle")
def simulate(event_id: int, scores: ScoreIn, db: Session = Depends(get_db)):
    # Local development tool, intentionally shared across demo accounts.
    event = db.get(Event, event_id)
    if event and event.feed:
        raise HTTPException(409, "Real NFL games are settled only by the score provider.")
    return settle_event(db, event_id, scores.away_score, scores.home_score)
