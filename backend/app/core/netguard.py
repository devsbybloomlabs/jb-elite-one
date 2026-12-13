"""P24 (SEC-B-24): the server fetches a few addresses an admin types in (map tiles, Bloom embed check). Refuse ones
that resolve to this machine or a private network, so a saved setting can't be used to probe the inside of the host."""

import asyncio
import ipaddress
import socket
from urllib.parse import urlparse


def _private(ip: str) -> bool:
    a = ipaddress.ip_address(ip)
    return a.is_private or a.is_loopback or a.is_link_local or a.is_reserved or a.is_multicast or a.is_unspecified


async def public_url(url: str) -> bool:
    """True when the URL is http(s) and every address its host resolves to is public."""
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return False
    try:
        infos = await asyncio.get_running_loop().run_in_executor(None, socket.getaddrinfo, u.hostname, None)
    except OSError:
        return False
    ips = {i[4][0] for i in infos}
    return bool(ips) and not any(_private(ip) for ip in ips)
