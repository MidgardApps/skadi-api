"""The vectors of protocol 1.2: the sealed document of a refund."""

import json

import pytest
from cryptography.exceptions import InvalidTag

import reference as ref
import vectors
import vectors_1_2


def test_the_committed_vectors_are_reproduced() -> None:
    """Every value equals the file."""
    built = json.dumps(vectors_1_2.build(), indent=2, ensure_ascii=False) + "\n"
    assert vectors_1_2.TARGET.read_text(encoding="utf-8") == built


def test_the_team_opens_the_document() -> None:
    """The padding hides the length of the names."""
    opened = ref.unseal(
        vectors.team_key(), vectors_1_2.sealed_refund(), vectors_1_2.refund_context()
    )
    assert opened == ref.padded(vectors_1_2.FIELDS)
    assert len(opened) % ref.PADDING == 0


@pytest.mark.parametrize("name", ["team", "version", "athlete", "refund", "amount", "fields"])
def test_a_document_with_another_context_stays_closed(name: str) -> None:
    """A changed amount, or a document moved to another request, does not open."""
    bound = vectors_1_2.refund_context(**{name: 7})
    with pytest.raises(InvalidTag):
        ref.unseal(vectors.team_key(), vectors_1_2.sealed_refund(), bound)
