"""Which answers of a provider count."""

from collections.abc import Callable

import httpx
import pytest
from pydantic import SecretStr

from skadi.llm.transport import ModelError, Profile, Question, http_model, no_model

QUESTION = Question("What to do", "The text", {"type": "object"})


def _profile(provider: str) -> Profile:
    """Return a model with a key."""
    return Profile(provider, "m-1", SecretStr("made-up-key"))


def _ask(provider: str, reply: Callable[[httpx.Request], httpx.Response]) -> str:
    """Ask a made-up provider."""
    return http_model(httpx.MockTransport(reply))(QUESTION, _profile(provider))


def _chat(text: str | None, reason: str = "stop") -> dict[str, object]:
    """Write a chat completion."""
    return {"choices": [{"message": {"content": text}, "finish_reason": reason}]}


def _message(text: str, reason: str = "end_turn") -> dict[str, object]:
    """Write an Anthropic message."""
    blocks = [{"type": "thinking", "text": "x"}, {"type": "text", "text": text}]
    return {"content": blocks, "stop_reason": reason}


@pytest.mark.parametrize(
    ("provider", "status", "body", "reason"),
    [
        ("openai", 401, {"error": "made-up-key"}, "HTTP 401"),
        ("anthropic", 302, {}, "HTTP 302"),
        ("openai", 200, _chat("{}", "length"), "cut"),
        ("gemini", 200, _chat("{}", "content_filter"), "cut"),
        ("anthropic", 200, _message("{}", "max_tokens"), "cut"),
        ("anthropic", 200, _message("{}", "refusal"), "cut"),
        ("openai", 200, _chat(None), "empty"),
        ("openai", 200, {"choices": []}, "empty"),
        ("anthropic", 200, _message("  "), "empty"),
        ("openai", 200, {"choices": 3}, "unreadable"),
    ],
)
def test_an_answer_that_cannot_be_used(
    provider: str, status: int, body: dict[str, object], reason: str
) -> None:
    """The reason repeats nothing of the answer."""
    with pytest.raises(ModelError) as caught:
        _ask(provider, lambda _request: httpx.Response(status, json=body))
    assert str(caught.value) == reason


def test_a_provider_that_is_down() -> None:
    """Only the kind of the error stays."""

    def reply(request: httpx.Request) -> httpx.Response:
        """Take too long."""
        raise httpx.ReadTimeout("made-up-key", request=request)

    with pytest.raises(ModelError, match="^ReadTimeout$"):
        _ask("openai", reply)


def test_without_a_way_out_there_is_no_model() -> None:
    """The API never asks a provider."""
    with pytest.raises(ModelError, match="^off$"):
        no_model(QUESTION, _profile("openai"))
