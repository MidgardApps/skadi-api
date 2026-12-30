"""The worker process. It plans periodic jobs and runs due ones."""

import signal
import threading
from collections.abc import Callable, Mapping
from datetime import timedelta

from sqlalchemy.orm import Session

from skadi import mailing
from skadi.auth import challenges, devices, factor_keys, factor_setup, passkeys, sessions, throttle
from skadi.catalog import sync
from skadi.config import Settings, load_settings, validate_settings
from skadi.deps import Context, make_context
from skadi.jobs.alive import beat
from skadi.jobs.models import Job
from skadi.jobs.queue import claim, enqueue, fail, finish, prune
from skadi.lists import job as lists
from skadi.llm import choice, layouts, trial
from skadi.logging import configure_logging, log
from skadi.notices import news
from skadi.notices.notify import deliver_push
from skadi.results import pages
from skadi.teams import invitations
from skadi.vault import audit, expiry

type Handler = Callable[[Context, Session, dict[str, str]], None]

_IDLE_SECONDS = 2.0


def _clean(app: Context, db: Session, _payload: dict[str, str]) -> None:
    """Delete rows that no longer matter."""
    throttle.prune(db, app.now())
    sessions.prune(db, app.now())
    challenges.prune(db, app.now())
    factor_setup.prune(db, app.now())
    passkeys.prune(db, app.now())
    invitations.prune(db, app.now())
    devices.prune(db, app.now())
    pages.prune(db, app.now())
    layouts.prune(app, db)
    prune(db, app.now())


def _change_keys(app: Context, db: Session, payload: dict[str, str]) -> None:
    """Encrypt what the server keeps with a new `AUDIT_SECRET`."""
    factor_keys.change_keys(app, db, payload)
    choice.change_key(app, db)


HANDLERS: Mapping[str, Handler] = {
    "mail": mailing.deliver,
    "clean": _clean,
    "catalog": sync.refresh,
    "catalog_review": sync.review,
    "expire": expiry.expire,
    "audit_handover": audit.hand_over_all,
    "factor_keys": _change_keys,
    "remind": news.remind,
    "push": deliver_push,
    "results_plan": lists.plan,
    "results": lists.fetch,
    "result_page": pages.fetch,
    "layout": layouts.answer_waiting,
    "model_test": trial.run,
}
PERIODS: Mapping[str, timedelta] = {
    "clean": timedelta(hours=1),
    "expire": timedelta(minutes=1),
    "audit_handover": timedelta(hours=1),
    "factor_keys": timedelta(hours=1),
    "remind": timedelta(hours=1),
    "catalog": timedelta(minutes=15),
    "catalog_review": timedelta(days=1),
    "results_plan": timedelta(hours=6),
}

# Jobs that send a request to the scraper.
_EXTERNAL = frozenset({"catalog", "catalog_review"})


def _is_on(settings: Settings, kind: str) -> bool:
    """Tell whether the settings allow a periodic job."""
    if kind == "results_plan":
        return settings.results_fetch
    return settings.catalog_sync or kind not in _EXTERNAL


def plan(app: Context, db: Session) -> None:
    """Queue each periodic job once per period, however many workers run."""
    now = app.now()
    for kind, period in PERIODS.items():
        if not _is_on(app.settings, kind):
            continue
        number = int(now.timestamp() // period.total_seconds())
        enqueue(db, now, kind, key=f"{kind}:{number}")
    db.commit()


def run_one(app: Context) -> bool:
    """Run one due job and return whether there was one."""
    with app.sessions() as db:
        plan(app, db)
        job = claim(db, app.now())
        # Before the job, because a first copy of the calendar takes minutes.
        beat()
        if job is None:
            return False
        _run(app, db, job)
        return True


def _run(app: Context, db: Session, job: Job) -> None:
    """Run a claimed job. Its writes and its result are one transaction."""
    try:
        HANDLERS[job.kind](app, db, job.payload)
    except Exception as error:
        db.rollback()
        fail(job, app.now(), error)
        log("job failed", kind=job.kind, job_id=str(job.id), error=type(error).__name__)
    else:
        finish(job)
        log("job done", kind=job.kind, job_id=str(job.id))
    db.commit()


def loop(app: Context, stop: threading.Event) -> None:
    """Run jobs until the process is asked to stop."""
    while not stop.is_set():
        try:
            busy = run_one(app)
        except Exception as error:
            log("worker cannot reach the queue", error=type(error).__name__)
            busy = False
        if not busy:
            stop.wait(_IDLE_SECONDS)


def main() -> None:
    """Start the worker."""
    settings = load_settings()
    validate_settings(settings)
    configure_logging()
    stop = threading.Event()
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda _signal, _frame: stop.set())
    loop(make_context(settings), stop)


if __name__ == "__main__":
    main()
