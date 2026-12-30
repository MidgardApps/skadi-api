"""What goes to a provider, and which answers count."""

from collections.abc import Callable

import httpx
import pytest
from pydantic import SecretStr

from jsonkit import tree
from skadi.llm.transport import Profile, Question, http_model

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
    ("provider", "address"),
    [
        ("openai", "https://api.openai.com/v1/chat/completions"),
        ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"),
    ],
)
def test_two_providers_have_the_chat_format(provider: str, address: str) -> None:
    """The schema goes with the question."""
    seen: list[httpx.Request] = []

    def reply(request: httpx.Request) -> httpx.Response:
        """Keep the request."""
        seen.append(request)
        return httpx.Response(200, json=_chat("yes"))

    assert _ask(provider, reply) == "yes"
    (sent,) = seen
    assert (sent.method, str(sent.url)) == ("POST", address)
    assert sent.headers["authorization"] == "Bearer made-up-key"
    assert sent.headers["content-type"] == "application/json"
    assert tree(sent.content) == {
        "model": "m-1",
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "answer", "schema": {"type": "object"}},
        },
        "messages": [
            {"role": "system", "content": "What to do"},
            {"role": "user", "content": "The text"},
        ],
    }


def test_anthropic_has_its_own_format() -> None:
    """Only the text of the answer counts, not the thoughts."""
    seen: list[httpx.Request] = []

    def reply(request: httpx.Request) -> httpx.Response:
        """Keep the request."""
        seen.append(request)
        return httpx.Response(200, json=_message("yes"))

    assert _ask("anthropic", reply) == "yes"
    (sent,) = seen
    assert str(sent.url) == "https://api.anthropic.com/v1/messages"
    assert sent.headers["x-api-key"] == "made-up-key"
    assert sent.headers["anthropic-version"]
    assert "authorization" not in sent.headers
    assert tree(sent.content) == {
        "model": "m-1",
        "max_tokens": 4000,
        "system": "What to do",
        "messages": [{"role": "user", "content": "The text"}],
        "output_config": {"format": {"type": "json_schema", "schema": {"type": "object"}}},
    }
