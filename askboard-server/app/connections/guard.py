"""The private network guard (plan 01 section 4.5).

Before a connection to a host is opened, the host is resolved and every address it resolves to is
checked. Loopback, private, link-local (the cloud metadata address 169.254.169.254 included), carrier-grade
NAT, unspecified, multicast and reserved addresses are refused, unless the instance setting
DV_ALLOW_PRIVATE_NETWORKS is on. The caller then connects to the checked address (not a second DNS lookup),
so a DNS answer can't change between the check and the connect.
"""

from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import dataclass

from app.config import get_settings

CGNAT = ipaddress.ip_network("100.64.0.0/10")
# A host name or an IP literal; no spaces, schemes, paths or ports.
_HOST = re.compile(r"^[A-Za-z0-9._:\-\[\]]{1,253}$")


class AddressRefused(Exception):
    """The host is not allowed or can't be resolved. `step` is always "address"."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def not_found_message(host: str) -> str:
    return f"Couldn't find {host}. Check the host name."


def private_message(host: str) -> str:
    return (
        f"{host} is on a private network, and private addresses aren't allowed here. "
        "Ask your administrator to allow them."
    )


def is_private(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped  # ::ffff:10.0.0.1 is 10.0.0.1
    return (
        address.is_loopback
        or address.is_private
        or address.is_link_local
        or address.is_unspecified
        or address.is_multicast
        or address.is_reserved
        or (isinstance(address, ipaddress.IPv4Address) and address in CGNAT)
        or not address.is_global
    )


@dataclass(frozen=True)
class Resolved:
    host: str  # as typed (TLS still verifies this name)
    address: str  # the checked IP to connect to


def clean_host(host: str) -> str:
    """Strip spaces and a pasted scheme or trailing slash ("https://db.example.com/" -> "db.example.com")."""
    host = host.strip()
    host = re.sub(r"^[a-z][a-z0-9+.-]*://", "", host, flags=re.IGNORECASE)
    return host.rstrip("/")


def resolve(host: str, port: int | None = None) -> Resolved:
    """Resolve and check `host`. Raises AddressRefused with the plan's message."""
    if not host or not _HOST.match(host):
        raise AddressRefused(not_found_message(host or "the host"))
    literal = host.strip("[]")
    try:
        infos = socket.getaddrinfo(literal, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:
        raise AddressRefused(not_found_message(host)) from exc
    addresses: list[str] = []
    for info in infos:
        text = str(info[4][0]).split("%", 1)[0]  # drop an IPv6 zone id
        if text not in addresses:
            addresses.append(text)
    if not addresses:
        raise AddressRefused(not_found_message(host))
    if not get_settings().allow_private_networks:
        for text in addresses:
            if is_private(ipaddress.ip_address(text)):
                raise AddressRefused(private_message(host))
    # Prefer IPv4: container networks often have no IPv6 route.
    addresses.sort(key=lambda a: ":" in a)
    return Resolved(host=host, address=addresses[0])
