from typing import Annotated

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.models import User
from app.database.session import get_session

Db = Annotated[Session, Depends(get_session, scope="function")]
Config = Annotated[Settings, Depends(get_settings)]


def current_user(session: Db) -> User:
    """The seeded local user. Replace this dependency to add authentication (TD-14)."""
    return session.scalars(select(User).order_by(User.id).limit(1)).one()


CurrentUser = Annotated[User, Depends(current_user)]
