"""Whether the service does its work, for app admins."""

from admins import keeper
from calendar_kit import make_facts
from kit import Town
from skadi import __version__
from skadi.admin.state_routes import ServiceState
from skadi.jobs.queue import enqueue


def test_the_state_counts_the_jobs_of_each_kind(town: Town) -> None:
    """A job that fails names only the type of its error."""
    town.world.calendar.put(make_facts(), town.world.now)
    admin = keeper(town)
    town.sync()
    town.world.mail_works = False
    with town.app.sessions() as db:
        enqueue(db, town.world.now, "mail", {"about": "exists", "id": str(admin.person.id)})
        db.commit()
    town.work()
    state = admin.person.get("/admin/state", ServiceState)
    assert (state.version, state.registration_open, state.results_fetch) == (
        __version__,
        True,
        False,
    )
    assert state.races == 1
    jobs = {job.kind: job for job in state.jobs}
    assert (jobs["mail"].waiting, jobs["mail"].last_error) == (1, "ConnectionError")
    assert (jobs["catalog"].waiting, jobs["catalog"].failed) == (0, 0)
    assert jobs["catalog"].last_done_at is not None
    for _ in range(5):
        town.pass_time(hours=12)
        town.work()
    jobs = {job.kind: job for job in admin.person.get("/admin/state", ServiceState).jobs}
    assert (jobs["mail"].waiting, jobs["mail"].failed) == (0, 1)
