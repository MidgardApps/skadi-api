"""Connect only to public addresses, so no page leads the worker into a private network."""

import socket
from collections.abc import Callable
from ipaddress import ip_address

import httpx

type LookUp = Callable[[str], list[str]]


def look_up(host: str) -> list[str]:
    """Return the addresses of a host."""
    found = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    return [str(entry[4][0]) for entry in found]


def is_public(address: str) -> bool:
    """Tell whether an address is on the public internet."""
    parsed = ip_address(address)
    return parsed.is_global and not parsed.is_multicast


class PublicOnly(httpx.BaseTransport):
    """Asks the name once, checks every address, and connects to the one that it checked.

    A name that answers with another address a moment later changes nothing.
    """

    def __init__(self, inner: httpx.BaseTransport | None = None, names: LookUp = look_up) -> None:
        """Keep the real transport. Tests replace both."""
        self._inner = inner or httpx.HTTPTransport()
        self._names = names

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        """Send a request to a public address. The certificate still has to name the host."""
        host = request.url.host
        try:
            addresses = self._names(host)
        except (OSError, UnicodeError) as error:
            raise httpx.ConnectError("unknown host", request=request) from error
        if not addresses or not all(map(is_public, addresses)):
            raise httpx.ConnectError("not a public address", request=request)
        # The header `host` keeps the name, because the request was built with it.
        request.extensions = {**request.extensions, "sni_hostname": host}
        request.url = request.url.copy_with(host=addresses[0])
        return self._inner.handle_request(request)

    def close(self) -> None:
        """Close the connections."""
        self._inner.close()
