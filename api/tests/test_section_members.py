"""Who comes into a section, and who decides it."""

from kit import Town
from sections import add, club, ident, inside, put, seen
from skadi.teams.routes import TeamView


def test_everybody_joins_and_leaves_on_their_own(town: Town) -> None:
    """As an athlete. Nobody makes themselves an admin."""
    ana, rui = town.person("Ana"), town.person("Rui")
    team = town.team(ana, rui)
    trail = add(ana, team, "Trail")
    own = f"{trail}/members/{rui.id}"
    assert rui.refused("PUT", own, {"role": "admin"}) == "admin_only"
    put(rui, trail, rui)
    assert rui.refused("PUT", own, {"role": "admin"}) == "admin_only"
    assert rui.refused("PUT", f"{trail}/members/{ana.id}", {}) == "admin_only"
    assert seen(rui, team) == {"Trail": (1, "athlete")}
    rui.call("DELETE", own, status=204)
    assert rui.refused("DELETE", own, status=404) == "not_found"


def test_an_admin_of_a_section_chooses_its_people(town: Town) -> None:
    """Also other admins. Only the admins of the team take the rights of an admin away."""
    ana, rui, eva, team, trail = club(town)
    assert inside(eva, trail) == {"Eva": "athlete", "Rui": "admin"}
    assert [str(found) for found in rui.get(team, TeamView).leads] == [ident(trail)]
    theirs = f"{trail}/members/{eva.id}"
    put(rui, trail, eva, "admin")
    assert rui.refused("PUT", theirs, {"role": "athlete"}) == "admin_only"
    assert rui.refused("DELETE", theirs) == "admin_only"
    put(rui, trail, rui, "athlete")
    assert rui.refused("PUT", f"{trail}/members/{rui.id}", {"role": "admin"}) == "admin_only"
    assert inside(ana, trail) == {"Eva": "admin", "Rui": "athlete"}
    road = add(ana, team, "Estrada", "road")
    assert eva.refused("PUT", f"{road}/members/{rui.id}", {}) == "admin_only"


def test_only_members_of_the_team_are_in_a_section(town: Town) -> None:
    """Leaving the team ends the place in its sections."""
    ana, rui, _, team, trail = club(town)
    zed = town.person("Zé")
    assert ana.refused("PUT", f"{trail}/members/{zed.id}", {}, 404) == "not_found"
    ana.call("DELETE", f"{team}/members/{rui.id}", status=204)
    assert inside(ana, trail) == {"Eva": "athlete"}
