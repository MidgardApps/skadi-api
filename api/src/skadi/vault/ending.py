"""End keys, and turn what was sealed to them into questions.

The caller of each function holds the lock of the team.
"""

from collections.abc import Collection, Iterable
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from skadi.deps import Context
from skadi.notices.notify import notify
from skadi.refunds.keep import drop_documents, refunds_of
from skadi.season.models import Enrollment, TeamRace
from skadi.teams.models import SectionMember
from skadi.vault.audit import lock_athletes, record
from skadi.vault.drops import event_of, lock_envelopes
from skadi.vault.models import Envelope, SectionKey, SectionKeyWrap, TeamKeyWrap
from skadi.vault.sharing import reask
from skadi.vault.target import key_of, key_section, key_sections, newest_key


def lock_sharers(db: Session, team_id: UUID, *others: UUID) -> None:
    """Lock everybody who shares something with a team, in one go and in ascending order.

    The job that deletes old data takes these locks without the one of the team.
    """
    shared = db.scalars(select(Envelope.user_id).where(Envelope.team_id == team_id)).all()
    lock_athletes(db, {*others, *shared, *(row.user_id for row in refunds_of(db, team_id))})


def _rekey(app: Context, db: Session, rows: Iterable[Envelope]) -> list[Envelope]:
    """Turn envelopes into questions."""
    found, now = lock_envelopes(db, [row.id for row in rows]), app.now()
    for row in found:
        record(app, db, event_of(row, "rekeyed", None))
        db.delete(row)
        db.flush()
        reask(db, row, now)
    return found


def retire(app: Context, db: Session, team_id: UUID) -> None:
    """Stop using the key of the team. Open envelopes become questions, refunds need a document."""
    key = newest_key(db, team_id)
    if key is None or key.retired_at is not None:
        return
    lock_sharers(db, team_id)
    key.retired_at = app.now()
    sealed = select(Envelope).where(Envelope.team_id == team_id, Envelope.section_id.is_(None))
    _rekey(app, db, db.scalars(sealed).all())
    drop_documents(app, db, refunds_of(db, team_id), "rekeyed", None)
    db.execute(delete(TeamKeyWrap).where(TeamKeyWrap.team_id == team_id))


def retire_sections(app: Context, db: Session, team_id: UUID, sections: Collection[UUID]) -> None:
    """Stop using the keys of some sections. The one of the team stays."""
    if not sections:
        return
    lock_sharers(db, team_id)
    db.execute(
        update(SectionKey)
        .where(SectionKey.section_id.in_(sections), SectionKey.retired_at.is_(None))
        .values(retired_at=app.now())
    )
    _rekey(app, db, db.scalars(select(Envelope).where(Envelope.section_id.in_(sections))).all())
    db.execute(delete(SectionKeyWrap).where(SectionKeyWrap.section_id.in_(sections)))


def _leads(db: Session, team_id: UUID, user_id: UUID) -> set[UUID]:
    """Return the sections of a team that somebody leads."""
    rows = select(SectionMember.section_id).where(
        SectionMember.team_id == team_id,
        SectionMember.user_id == user_id,
        SectionMember.role == "admin",
    )
    return set(db.scalars(rows))


def admin_ended(app: Context, db: Session, team_id: UUID, user_id: UUID) -> None:
    """End the keys that somebody loses who is no longer an admin of the team."""
    lost = key_sections(db, team_id) - _leads(db, team_id, user_id)
    retire(app, db, team_id)
    retire_sections(app, db, team_id, lost)


def member_ended(app: Context, db: Session, team_id: UUID, user_id: UUID, role: str) -> None:
    """End the keys that somebody could have who leaves the team."""
    lost = key_sections(db, team_id)
    if role == "admin":
        retire(app, db, team_id)
    else:
        lost &= _leads(db, team_id, user_id)
    retire_sections(app, db, team_id, lost)


def align(app: Context, db: Session, entries: Iterable[TeamRace]) -> list[Envelope]:
    """Drop what is sealed to a key that is no longer the right one for its race, and ask again."""
    wrong: list[Envelope] = []
    for entry in entries:
        sealed = (
            select(Envelope)
            .join(Enrollment, Enrollment.id == Envelope.enrollment_id)
            .where(Enrollment.team_race_id == entry.id)
        )
        section_id = key_section(db, entry)
        wrong += [row for row in db.scalars(sealed) if row.section_id != section_id]
    lock_athletes(db, {row.user_id for row in wrong})
    return _rekey(app, db, wrong)


def follow(app: Context, db: Session, entry: TeamRace) -> None:
    """Bring envelopes in line after a race changed section, and tell athletes to share again."""
    now = app.now()
    key = key_of(db, entry.team_id, key_section(db, entry))
    for row in align(app, db, [entry]):
        # Without a key nobody can share yet. The next key tells everybody with an open question.
        if key is not None and key.retired_at is None:
            about = f"{row.enrollment_id}:{now.isoformat()}"
            notify(db, now, [row.user_id], "share_again", row.team_id, entry.race_id, about)
