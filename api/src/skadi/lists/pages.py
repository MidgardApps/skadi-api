"""Download public pages of results, from a short list of sites and with respect for their rules."""

import threading
import time
from collections.abc import Callable
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from skadi import __version__

# Read on 2026-12-28: their robots.txt and their terms allow it, and their pages have the rows.
# stopandgo.net and acorrer.pt forbid it. lap2go.com loads its rows with a script.
ALLOWED_HOSTS = frozenset({"recordepessoal.pt", "trilhoperdido.com", "xistarca.pt"})
_AGENT = f"skadi/{__version__} (+https://github.com/pirlruc/skadi-api)"
_MAX_BYTES = 4 * 1024 * 1024
_MAX_REDIRECTS = 3
_PAUSE_SECONDS = 2.0

type ReadPage = Callable[[str], str]


class PageRefused(Exception):
    """The page cannot or must not be read."""


def is_allowed(address: str) -> bool:
    """Tell whether an address is on a site that may be read, without a login or a port."""
    try:
        parts = urlsplit(address)
        plain = parts.port is None and parts.username is None
    except ValueError:
        return False
    host = (parts.hostname or "").removeprefix("www.")
    return plain and parts.scheme in {"http", "https"} and host in ALLOWED_HOSTS


def _secure(address: str) -> str:
    """Refuse other sites, and always use HTTPS, so the certificate proves the site."""
    if not is_allowed(address):
        raise PageRefused("site")
    return urlsplit(address)._replace(scheme="https", fragment="").geturl()


class Pages:
    """One slow reader for the whole process."""

    def __init__(self, client: httpx.Client, pause: float = _PAUSE_SECONDS) -> None:
        """Keep the client. The rules of each site are read once."""
        self._client = client
        self._pause = pause
        self._rules: dict[str, RobotFileParser] = {}
        self._turn = threading.Lock()

    def read(self, address: str) -> str:
        """Return the text of a page. Each redirect has to stay on an allowed site."""
        for _ in range(_MAX_REDIRECTS + 1):
            address = _secure(address)
            if not self._rules_of(address).can_fetch(_AGENT, address):
                raise PageRefused("robots")
            reply, body = self._get(address)
            if not reply.is_redirect:
                if reply.status_code != httpx.codes.OK:
                    raise PageRefused(str(reply.status_code))
                return body.decode(reply.charset_encoding or "utf-8", errors="replace")
            address = urljoin(address, reply.headers.get("location", ""))
        raise PageRefused("redirects")

    def _rules_of(self, address: str) -> RobotFileParser:
        """Return the robots.txt of a site. Without one, everything may be read."""
        host = urlsplit(address).netloc
        if host not in self._rules:
            reply, body = self._get(f"https://{host}/robots.txt")
            if reply.is_server_error:
                raise PageRefused("robots")
            rules = RobotFileParser()
            rules.parse(
                body.decode("utf-8", errors="replace").splitlines() if reply.is_success else []
            )
            self._rules[host] = rules
        return self._rules[host]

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
                            raise PageRefused("size")
            except httpx.HTTPError as error:
                raise PageRefused(type(error).__name__) from error
        return reply, bytes(body)


def http_pages() -> ReadPage:
    """Build the reader of public pages."""
    client = httpx.Client(
        timeout=httpx.Timeout(20, connect=5), headers={"user-agent": _AGENT}, follow_redirects=False
    )
    return Pages(client).read
