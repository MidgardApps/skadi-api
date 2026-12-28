"""Sections of a team, and who decides who is in them."""

from kit import Town
from people import Json
from sections import add, ident, seen


def test_admins_keep_the_list_of_sections(town: Town) -> None:
    """A name is used once in a team, and another team can use it too."""
    ana, rui = town.person("Ana"), town.person("Rui")
    team = town.team(ana, rui)
    trail, _ = add(ana, team, "Trail"), add(ana, team, "Estrada", "road")
    assert seen(rui, team) == {"Estrada": (0, None), "Trail": (0, None)}
    again: Json = {"name": "Trail"}
    assert ana.refused("POST", f"{team}/sections", again, 409) == "name_taken"
    assert ana.refused("PUT", trail, {"name": "Estrada"}, 409) == "name_taken"
    ana.call("PUT", trail, {"name": "Trilhos", "kind": "trail"})
    for method, path in (("POST", f"{team}/sections"), ("PUT", trail), ("DELETE", trail)):
        assert rui.refused(method, path, again) == "admin_only"
    ana.call("DELETE", trail, status=204)
    assert seen(rui, team) == {"Estrada": (0, None)}
    add(ana, town.team(ana), "Estrada")


def test_a_section_is_hidden_from_other_teams(town: Town) -> None:
    """Also when the caller is an admin of the other team."""
    ana, zed = town.person("Ana"), town.person("Zé")
    trail = add(ana, town.team(ana), "Trail")
    other = f"{town.team(zed)}/sections/{ident(trail)}"
    assert zed.refused("GET", f"{other}/members", status=404) == "not_found"
    assert zed.refused("PUT", other, {"name": "Meu"}, 404) == "not_found"
    assert zed.refused("PUT", f"{other}/members/{zed.id}", {}, 404) == "not_found"
    assert zed.refused("DELETE", other, status=404) == "not_found"


def test_a_team_has_a_bounded_number_of_sections(town: Town) -> None:
    """The list has no pages, so it has a limit."""
    ana = town.person("Ana")
    team = town.team(ana)
    for number in range(20):
        add(ana, team, f"Secção {number}")
    assert ana.refused("POST", f"{team}/sections", {"name": "Mais"}, 409) == "too_many"
