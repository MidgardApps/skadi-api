"""What the admins of a team see and decide in its league."""

from kit import Town
from league import boards, bring, league, runs, training
from people import Json


def test_only_admins_read_the_runs_of_others(town: Town) -> None:
    """Everybody else sees the boards."""
    team, (ana, rui, eva) = league(town, "Ana", "Rui", "Eva")
    bring(rui, team, training())
    query = f"year=2027&user_id={rui.id}"
    assert len(runs(ana, team, query)) == 1
    assert eva.refused("GET", f"{team}/league/runs?{query}") == "admin_only"
    assert [row[1] for row in boards(eva, team)["distance"]] == ["Rui"]


def test_an_admin_hides_an_impossible_run(town: Town) -> None:
    """The athlete reads why. Another team does not find the run."""
    team, (ana, rui) = league(town, "Ana", "Rui")
    run = bring(rui, team, training())
    path = f"{team}/league/runs/{run.id}/hidden"
    why: Json = {"reason": "Foi de bicicleta."}
    assert rui.refused("PUT", path, why) == "admin_only"
    ana.call("PUT", path, why, 204)
    assert boards(ana, team) == {}
    assert runs(rui, team)[0].hidden_reason == "Foi de bicicleta."
    other, (eva,) = league(town, "Eva")
    assert eva.refused("PUT", path.replace(team, other), why, 404) == "not_found"
    ana.call("DELETE", path, status=204)
    assert boards(ana, team)["runs"] == [(1, "Rui", 1)]
