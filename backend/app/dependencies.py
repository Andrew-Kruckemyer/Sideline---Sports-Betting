import os
from uuid import uuid4

from fastapi import Cookie, Depends, Response
from sqlalchemy.orm import Session

from .database import get_db
from .models import User


def get_user(response: Response, sideline_session: str | None = Cookie(default=None), db: Session = Depends(get_db)) -> User:
    user = db.get(User, sideline_session) if sideline_session else None
    if user is None:
        user = User(id=str(uuid4()), balance_cents=1_000_000)
        db.add(user)
        db.commit()
        response.set_cookie(
            "sideline_session", user.id, httponly=True, samesite="strict",
            secure=os.getenv("COOKIE_SECURE", "false").lower() == "true", max_age=365 * 24 * 3600,
        )
    return user
