"""Routes of how a person wants to hear from the app."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from skadi.auth.caller import Caller
from skadi.deps import App, Db
from skadi.errors import ApiError
from skadi.fields import Body
from skadi.notices.models import CalendarFeed, NoticeSettings, PushAddress
from skadi.notices.push import is_push_service, push_key
from skadi.tokens import link_token
from skadi.vault.audit import lock_athlete

router = APIRouter(prefix="/api/v1/me/notices", tags=["notices"])

# The worker calls every address of a person one after the other.
MOST_BROWSERS = 10


class Channels(Body):
    """Which channels are on. The app always shows every notice."""

    mail: bool


class ChannelsView(BaseModel):
    """The settings, the key for push, and the address of the calendar."""

    mail: bool
    push_key: str
    browsers: int
    calendar_url: str | None


class Browser(Body):
    """The address that the push service of a browser gave."""

    address: Annotated[str, Field(max_length=1000)]


def _view(app: App, db: Db, user_id: UUID) -> ChannelsView:
    """Show the settings."""
    chosen = db.get(NoticeSettings, user_id)
    feed = db.scalars(select(CalendarFeed).where(CalendarFeed.user_id == user_id)).one_or_none()
    link = link_token(app.settings, "calendar", feed.id) if feed else None
    browsers = db.scalars(select(PushAddress.id).where(PushAddress.user_id == user_id)).all()
    return ChannelsView(
        mail=chosen.mail if chosen else True,
        push_key=push_key(app.settings),
        browsers=len(browsers),
        calendar_url=f"{app.settings.public_url}/api/v1/calendar/{link}.ics" if link else None,
    )


@router.get("/settings")
def get_settings(caller: Caller, app: App, db: Db) -> ChannelsView:
    """Return the settings."""
    return _view(app, db, caller.user.id)


@router.put("/settings")
def put_settings(body: Channels, caller: Caller, app: App, db: Db) -> ChannelsView:
    """Switch channels on or off."""
    # A second click waits for the first and finds its row.
    lock_athlete(db, caller.user.id)
    db.merge(NoticeSettings(user_id=caller.user.id, mail=body.mail))
    db.commit()
    return _view(app, db, caller.user.id)


@router.post("/browsers", status_code=204)
def add_browser(body: Browser, caller: Caller, db: Db) -> None:
    """Wake this browser when there is a notice. It may have belonged to another account."""
    if not is_push_service(body.address):
        raise ApiError(422, "unknown_push_service", "Este navegador não é suportado.")
    user_id = caller.user.id
    lock_athlete(db, user_id)
    others = db.scalar(
        select(func.count()).where(
            PushAddress.user_id == user_id, PushAddress.address != body.address
        )
    )
    if (others or 0) >= MOST_BROWSERS:
        raise ApiError(409, "too_many_browsers", "Já tens avisos em 10 dispositivos. Desliga um.")
    row = insert(PushAddress).values(user_id=user_id, address=body.address)
    db.execute(
        row.on_conflict_do_update(index_elements=[PushAddress.address], set_={"user_id": user_id})
    )
    db.commit()


@router.post("/browsers/forget", status_code=204)
def forget_browser(body: Browser, caller: Caller, db: Db) -> None:
    """Stop waking this browser."""
    db.execute(
        delete(PushAddress).where(
            PushAddress.address == body.address, PushAddress.user_id == caller.user.id
        )
    )
    db.commit()


@router.post("/calendar")
def new_calendar(caller: Caller, app: App, db: Db) -> ChannelsView:
    """Create the calendar address. An older address stops working."""
    # A second click waits for the first and finds its row.
    lock_athlete(db, caller.user.id)
    db.execute(delete(CalendarFeed).where(CalendarFeed.user_id == caller.user.id))
    db.add(CalendarFeed(user_id=caller.user.id))
    db.commit()
    return _view(app, db, caller.user.id)


@router.delete("/calendar", status_code=204)
def drop_calendar(caller: Caller, db: Db) -> None:
    """Stop the calendar address."""
    db.execute(delete(CalendarFeed).where(CalendarFeed.user_id == caller.user.id))
    db.commit()
