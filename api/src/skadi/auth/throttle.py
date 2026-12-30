"""Attempt limits that hold for every process, because the database counts them."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from ipaddress import IPv4Address, IPv4Network, IPv6Address, IPv6Network, ip_address, ip_network

from fastapi import Request
from sqlalchemy import case, delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from skadi.auth.models import Throttle
from skadi.config import Settings
from skadi.deps import Context
from skadi.errors import ApiError
from skadi.logging import log
from skadi.tokens import digest


@dataclass(frozen=True)
class Limit:
    """How many attempts one key may make in a window."""

    name: str
    attempts: int
    window: timedelta


# Both limits count an address and the place it is tried from, so a stranger cannot lock somebody
# out from another place. The guessing of one place is limited by LOGIN_IP.
LOGIN_PAIR = Limit("login-pair", 5, timedelta(minutes=15))
LOGIN_PAIR_HOUR = Limit("login-pair-hour", 20, timedelta(hours=1))
LOGIN_IP = Limit("login-ip", 30, timedelta(minutes=15))
# Whoever gets as far as a code has the password, so these limits lock out no innocent person.
CODE_CHALLENGE = Limit("code-challenge", 5, timedelta(minutes=5))
CODE_ACCOUNT = Limit("code-account", 10, timedelta(hours=1))
MAIL_ADDRESS = Limit("mail-address", 5, timedelta(hours=1))
MAIL_IP = Limit("mail-ip", 20, timedelta(hours=1))
# Invitations have limits of their own, so an admin cannot use up the password resets of an address.
INVITE_ADDRESS = Limit("invite-address", 5, timedelta(days=1))
INVITE_SENDER = Limit("invite-sender", 100, timedelta(hours=1))
# Each one makes the worker open a page that somebody chose.
RESULT_PAGE = Limit("result-page", 10, timedelta(days=1))


type Network = IPv4Network | IPv6Network

_PRIVATE = tuple(
    ip_network(name)
    for name in (
        "127.0.0.0/8",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "::1/128",
        "fc00::/7",
    )
)
_LISTED_HOPS = 10
# One internet connection gets a whole IPv6 network of this size, so its addresses count together.
_IPV6_PREFIX = 64


def proxy_policy(settings: Settings) -> tuple[list[Network], int]:
    """Return the networks of the proxies and how many entries of the header may be read."""
    if settings.trusted_proxy_networks:
        return list(settings.trusted_proxy_networks), _LISTED_HOPS
    if settings.trusted_proxies:
        return list(_PRIVATE), settings.trusted_proxies
    return [], 0


def _read(text: str) -> IPv4Address | IPv6Address | None:
    """Read an address, or nothing when the text is not one."""
    try:
        return ip_address(text.strip())
    except ValueError:
        return None


def client_ip(peer: str, header: str, networks: Sequence[Network], max_hops: int) -> str:
    """Return the caller's address. Only entries that a listed proxy added count.

    The header is read from the right. A listed address is a proxy and is skipped, the first other
    address is the caller, and text that is not an address stops the walk at the last proxy.
    """
    found = _read(peer)
    if found is None or not any(found in network for network in networks):
        return peer
    last = peer
    for entry in list(reversed(header.split(",")))[:max_hops]:
        address = _read(entry)
        if address is None:
            return last
        if not any(address in network for network in networks):
            return str(address)
        last = str(address)
    return last


def one_caller(address: str) -> str:
    """Return what the limits count as one caller: an IPv4 address, or a /64 network of IPv6."""
    found = _read(address)
    if not isinstance(found, IPv6Address):
        return address
    if found.ipv4_mapped is not None:
        return str(found.ipv4_mapped)
    return str(IPv6Network((int(found), _IPV6_PREFIX), strict=False))


def caller_address(request: Request, settings: Settings) -> str:
    """Return the caller of a request, as the limits count it."""
    peer = request.client.host if request.client else "unknown"
    networks, hops = proxy_policy(settings)
    header = request.headers.get("x-forwarded-for", "")
    return one_caller(client_ip(peer, header, networks, hops))


def spend(app: Context, db: Session, limit: Limit, value: str) -> None:
    """Count one attempt and refuse it above the limit."""
    if not within(app, db, limit, value):
        # The name of the limit, never the address. scripts/watch-refusals.sh counts these lines.
        log("attempts_blocked", kind=limit.name)
        raise ApiError(429, "too_many_attempts", "Demasiadas tentativas. Tenta mais tarde.")


def within(app: Context, db: Session, limit: Limit, value: str) -> bool:
    """Count one attempt and tell whether the limit allows it."""
    now = app.now()
    key = digest(app.settings, limit.name, value.casefold())
    fresh = insert(Throttle).values(key=key, resets_at=now + limit.window, attempts=1)
    over = Throttle.resets_at <= now
    attempts: int | None = db.scalar(
        fresh.on_conflict_do_update(
            index_elements=[Throttle.key],
            set_={
                "attempts": case((over, 1), else_=Throttle.attempts + 1),
                "resets_at": case((over, now + limit.window), else_=Throttle.resets_at),
            },
        ).returning(Throttle.attempts)
    )
    db.commit()
    return attempts is None or attempts <= limit.attempts


def spend_mail(request: Request, app: Context, db: Session, email: str) -> None:
    """Limit how many mails one caller or one address can cause."""
    spend(app, db, MAIL_IP, caller_address(request, app.settings))
    spend(app, db, MAIL_ADDRESS, email)


def forgive(app: Context, db: Session, limit: Limit, value: str) -> None:
    """Forget the attempts of a key after a success."""
    key = digest(app.settings, limit.name, value.casefold())
    db.execute(delete(Throttle).where(Throttle.key == key))


def prune(db: Session, now: datetime) -> None:
    """Delete the windows that are over."""
    db.execute(delete(Throttle).where(Throttle.resets_at <= now))
