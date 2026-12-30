"""Ask a language model one question, in the format of its provider. Only the worker calls it."""

from collections.abc import Callable
from dataclasses import dataclass, field
from json import dumps

import httpx
from pydantic import BaseModel, SecretStr, ValidationError

from skadi.llm.wire import Json

# The only addresses that get a key. Nobody can choose another one.
ENDPOINTS = {
    "anthropic": "https://api.anthropic.com/v1/messages",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    "openai": "https://api.openai.com/v1/chat/completions",
}
_ANTHROPIC_VERSION = "2026-10-21"
_MAX_TOKENS = 4_000
_TIMEOUT = 60.0
# Reasons to stop that leave no usable answer. A cut answer can still be JSON.
_CUT = frozenset({"length", "content_filter", "refusal", "max_tokens"})


class ModelError(Exception):
    """The model gave no usable answer. The text is short, and repeats nothing of a list."""


@dataclass(frozen=True)
class Profile:
    """A model with the key of its provider."""

    provider: str
    model: str
    key: SecretStr = field(repr=False)


@dataclass(frozen=True)
class Question:
    """A text, what to do with it, and the shape of the answer."""

    prompt: str
    text: str
    schema: Json


type AskModel = Callable[[Question, Profile], str]


class _ChatMessage(BaseModel):
    """Message of a chat completion."""

    content: str | None = None


class _ChatChoice(BaseModel):
    """Choice of a chat completion."""

    message: _ChatMessage = _ChatMessage()
    finish_reason: str | None = None


class _ChatAnswer(BaseModel):
    """Chat completion."""

    choices: list[_ChatChoice] = []


class _Block(BaseModel):
    """Content block of an Anthropic message."""

    type: str = ""
    text: str = ""


class _Message(BaseModel):
    """Anthropic message."""

    content: list[_Block] = []
    stop_reason: str | None = None


def no_model(_question: Question, _profile: Profile) -> str:
    """Stand for the model where nobody configured the way to it."""
    raise ModelError("off")


def http_model(transport: httpx.BaseTransport | None = None) -> AskModel:
    """Build the way to the providers. Tests replace the transport."""

    def ask(question: Question, profile: Profile) -> str:
        """Send a question, and return the text of the answer."""
        try:
            with httpx.Client(transport=transport, timeout=_TIMEOUT) as client:
                text = _FORMATS[profile.provider](client, question, profile)
        except httpx.HTTPError as error:
            raise ModelError(type(error).__name__) from error
        except ValidationError as error:
            raise ModelError("unreadable") from error
        if not text.strip():
            raise ModelError("empty")
        return text

    return ask


def _ask_chat(client: httpx.Client, question: Question, profile: Profile) -> str:
    """Use the chat completions format."""
    shape: Json = {
        "type": "json_schema",
        "json_schema": {"name": "answer", "schema": question.schema},
    }
    payload: Json = {
        "model": profile.model,
        "response_format": shape,
        "messages": [
            {"role": "system", "content": question.prompt},
            {"role": "user", "content": question.text},
        ],
    }
    key = profile.key.get_secret_value()
    reply = client.post(
        ENDPOINTS[profile.provider],
        content=dumps(payload),
        headers={"authorization": f"Bearer {key}", "content-type": "application/json"},
    )
    _check_status(reply)
    choices = _ChatAnswer.model_validate_json(reply.content).choices
    if not choices:
        return ""
    _check_end(choices[0].finish_reason)
    return choices[0].message.content or ""


def _ask_anthropic(client: httpx.Client, question: Question, profile: Profile) -> str:
    """Use the Messages format of the Claude API."""
    payload: Json = {
        "model": profile.model,
        "max_tokens": _MAX_TOKENS,
        "system": question.prompt,
        "messages": [{"role": "user", "content": question.text}],
        "output_config": {"format": {"type": "json_schema", "schema": question.schema}},
    }
    reply = client.post(
        ENDPOINTS["anthropic"],
        content=dumps(payload),
        headers={
            "x-api-key": profile.key.get_secret_value(),
            "anthropic-version": _ANTHROPIC_VERSION,
            "content-type": "application/json",
        },
    )
    _check_status(reply)
    message = _Message.model_validate_json(reply.content)
    _check_end(message.stop_reason)
    return "".join(block.text for block in message.content if block.type == "text")


def _check_status(reply: httpx.Response) -> None:
    """Refuse any status but 200. The body can repeat the question, so it is not kept."""
    if reply.status_code != httpx.codes.OK:
        raise ModelError(f"HTTP {reply.status_code}")


def _check_end(reason: str | None) -> None:
    """Refuse an answer that was cut."""
    if reason in _CUT:
        raise ModelError("cut")


_FORMATS: dict[str, Callable[[httpx.Client, Question, Profile], str]] = {
    "anthropic": _ask_anthropic,
    "gemini": _ask_chat,
    "openai": _ask_chat,
}
