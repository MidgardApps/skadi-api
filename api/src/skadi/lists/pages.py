"""Download public pages of results, slowly and with respect for the rules of each site.

The worker looks on its own only at a short list of sites. Another address comes from an athlete,
who wants the own result from that one page.
"""

import threading
import time
from collections.abc import Callable
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from skadi import __version__
from skadi.lists.addresses import PublicOnly

# Read on 2026-12-28: their robots.txt and their terms allow it, and their pages have the rows.
# stopandgo.net and acorrer.pt forbid it. lap2go.com loads its rows with a script.
ALLOWED_HOSTS = frozenset({"recordepessoal.pt", "trilhoperdido.com", "xistarca.pt"})
# Their terms or their robots.txt forbid it, so an athlete types the result.
_CLOSED_HOSTS = frozenset(
    {
        "aaram.pt",
        "acorrer.pt",
        "ahotu.com",
        "cronosport.pt",
        "racefinder.pt",
        "running.life",
        "stopandgo.net",
        "stopandgo.pro",
        "worldsmarathons.com",
    }
)
_AGENT = f"skadi/{__version__} (+https://github.com/MidgardApps/skadi-api)"
_MAX_BYTES = 4 * 1024 * 1024
_MAX_REDIRECTS = 3
_PAUSE_SECONDS = 2.0
# How long the robots.txt of a site counts. RFC 9309 allows at most a day.
_RULES_SECONDS = 86_400.0

type ReadPage = Callable[[str], str]


class PageRefused(Exception):
    """The page cannot or must not be read. A final refusal is the same tomorrow."""

    def __init__(self, reason: str, *, final: bool = False) -> None:
        """Keep a short reason without the address."""
        super().__init__(reason)
        self.final = final


def _host_of(address: str) -> str:
    """Return the host of a plain web address, or nothing for one with a login or a port."""
    try:
        parts = urlsplit(address)
        plain = parts.port is None and parts.username is None
    except ValueError:
        return ""
    if not plain or parts.scheme not in {"http", "https"}:
        return ""
    return (parts.hostname or "").rstrip(".")


def is_allowed(address: str) -> bool:
    """Tell whether an address is on a site that may be read without being asked."""
    return _host_of(address).removeprefix("www.") in ALLOWED_HOSTS


def is_open(address: str) -> bool:
    """Tell whether a page may be read for the athlete who gave it."""
    labels = _host_of(address).split(".")
    parents = {".".join(labels[start:]) for start in range(len(labels))}
    return len(labels) > 1 and not parents & _CLOSED_HOSTS


def _secure(address: str, may_read: Callable[[str], bool]) -> str:
    """Refuse other sites, and always use HTTPS, so the certificate proves the site."""
    if not may_read(address):
        raise PageRefused("site", final=True)
    return urlsplit(address)._replace(scheme="https", fragment="").geturl()


class Pages:
    """One slow reader for the whole process."""

    def __init__(
        self,
        client: httpx.Client,
        pause: float = _PAUSE_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        may_read: Callable[[str], bool] = is_allowed,
    ) -> None:
        """Keep the client. The rules of each site are read once a day."""
        self._client = client
        self._may_read = may_read
        self._pause = pause
        self._clock = clock
        self._rules: dict[str, tuple[float, RobotFileParser]] = {}
        self._turn = threading.Lock()

    def read(self, address: str) -> str:
        """Return the text of a page. Each redirect has to lead to a page that may be read."""
        for _ in range(_MAX_REDIRECTS + 1):
            address = _secure(address, self._may_read)
            if not self._rules_of(address).can_fetch(_AGENT, address):
                raise PageRefused("robots", final=True)
            reply, body = self._get(address)
            if not reply.is_redirect:
                if reply.status_code != httpx.codes.OK:
                    raise PageRefused(str(reply.status_code))
                if "1" in reply.headers.get_list("tdm-reservation", split_commas=True):
                    raise PageRefused("reserved", final=True)
                return body.decode(reply.charset_encoding or "utf-8", errors="replace")
            address = urljoin(address, "".join(reply.headers.get_list("location")))
        raise PageRefused("redirects", final=True)

    def _rules_of(self, address: str) -> RobotFileParser:
        """Return the robots.txt of a site. Without one, everything may be read."""
        host = urlsplit(address).netloc
        read_at, rules = self._rules.get(host, (0.0, None))
        if rules is None or self._clock() - read_at >= _RULES_SECONDS:
            reply, body = self._get(f"https://{host}/robots.txt")
            if reply.is_server_error:
                raise PageRefused("robots")
            rules = RobotFileParser()
            rules.parse(
                body.decode("utf-8", errors="replace").splitlines() if reply.is_success else []
            )
            self._rules[host] = (self._clock(), rules)
        return rules

    def _get(self, address: str) -> tuple[httpx.Response, bytes]:
        """Ask for one address after a pause, and stop at the size limit."""
        with self._turn:
            time.sleep(self._pause)
            try:
                with self._client.stream("GET", address) as reply:
                    body = bytearray()
                    for chunk in reply.iter_bytes():
                        body += chunk
                        if len(body) > _MAX_BYTES:
                            raise PageRefused("size", final=True)
            except httpx.HTTPError as error:
                raise PageRefused(type(error).__name__) from error
        return reply, bytes(body)


def http_pages(may_read: Callable[[str], bool]) -> ReadPage:
    """Build the reader of public pages."""
    client = httpx.Client(
        transport=PublicOnly(),
        timeout=httpx.Timeout(20, connect=5),
        headers={"user-agent": _AGENT},
        follow_redirects=False,
    )
    return Pages(client, may_read=may_read).read
