"""The vectors of protocol 2.1: the key of a section, and an envelope for it."""

import json

import pytest
from cryptography.exceptions import InvalidTag

import reference as ref
import vectors_2
import vectors_2_1


def test_the_committed_vectors_are_reproduced() -> None:
    """Every value equals the file."""
    built = json.dumps(vectors_2_1.build(), indent=2, ensure_ascii=False) + "\n"
    assert vectors_2_1.TARGET.read_text(encoding="utf-8") == built


def test_both_libraries_make_the_same_public_key() -> None:
    """The seed of the section gives the key that the other library computed."""
    assert ref.b64(vectors_2_1.section().public()[1]) == vectors_2_1.MADE.section.public_key
    assert vectors_2_1.MADE.admin.public_key == vectors_2.MADE.admin.public_key


@pytest.mark.parametrize("name", ["section_key", "envelope"])
def test_only_the_own_context_opens_a_message(name: str) -> None:
    """Nothing of a section passes for something of another section, or of the team."""
    receiver, plaintext, bound = vectors_2_1.examples()[name]
    message = vectors_2_1.seal(name)
    assert ref.unseal_twice(receiver, message, bound) == plaintext
    document = vectors_2_1.build()[name]["refused_contexts"]
    assert isinstance(document, dict)
    assert len(document) == 2
    for wrong in document.values():
        with pytest.raises(InvalidTag):
            ref.unseal_twice(receiver, message, str(wrong).encode())


def test_the_key_of_the_team_does_not_open_an_envelope_of_a_section() -> None:
    """The keys are different ones, so the right context alone does not help."""
    _, _, bound = vectors_2_1.examples()["envelope"]
    with pytest.raises(InvalidTag):
        ref.unseal_twice(vectors_2.team(), vectors_2_1.seal("envelope"), bound)


def test_a_fingerprint_names_its_kind() -> None:
    """The same keys show another text as a section than as a team."""
    public = vectors_2_1.section().public()
    texts = {
        ref.fingerprint_twice(kind, vectors_2_1.SECTION, public)
        for kind in ("section", "team", "user")
    }
    assert len(texts) == 3
