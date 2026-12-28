"""Compare names the way people write them: without accents, in any order, with initials.

The web app has the same rules in `names.ts`, and `tests/list_cases.json` holds both to them.
"""

import re
import unicodedata

_PARTICLES = frozenset({"de", "da", "do", "dos", "das", "e"})
_LONG_WORD = 4


def fold(text: str) -> str:
    """Write a text in small letters without accents or punctuation."""
    bare = "".join(
        letter
        for letter in unicodedata.normalize("NFD", text)
        if not unicodedata.combining(letter) and letter not in "ºª"
    )
    return re.sub(r"[\W_]+", " ", bare.lower()).strip()


def _parts(name: str) -> list[str]:
    """Return the words that tell people apart."""
    return [part for part in fold(name).split() if part not in _PARTICLES]


def _one_apart(first: str, second: str) -> bool:
    """Tell whether two words differ by at most one letter."""
    short, long = sorted((first, second), key=len)
    if len(long) - len(short) > 1:
        return False
    pairs = enumerate(zip(short, long, strict=False))
    start = next((at for at, (one, other) in pairs if one != other), None)
    if start is None:
        return True
    same = start + 1 if len(short) == len(long) else start
    return short[same:] == long[start + 1 :]


def _word_score(first: str, second: str) -> float:
    """Say how alike two words are. An initial stands for a word."""
    if first == second:
        return 1.0
    if len(first) == 1 or len(second) == 1:
        return 0.8 if first[0] == second[0] else 0.0
    alike = min(len(first), len(second)) >= _LONG_WORD and _one_apart(first, second)
    return 0.85 if alike else 0.0


def _pair_up(short: list[str], long: list[str]) -> float:
    """Find the best partner for each word. Each word of the longer name counts only once."""
    free, total = list(long), 0.0
    for word in short:
        scores = [_word_score(word, other) for other in free]
        best = max(scores, default=0.0)
        if best > 0:
            free.pop(scores.index(best))
        total += best
    return total


def likeness(first: str, second: str) -> float:
    """Say from 0 to 1 how alike two names are. Only the same words give 1."""
    short, long = sorted((_parts(first), _parts(second)), key=len)
    if not short:
        return 0.0
    score = _pair_up(short, long) / len(short)
    if len(short) == len(long):
        return min(score, 1.0)
    # A single word, or words left over, cannot make anybody sure.
    return min(score, 0.5 if len(short) == 1 else 0.9)
