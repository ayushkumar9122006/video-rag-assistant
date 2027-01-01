"""Download a video, audio, or image file from a direct link.

Only public addresses are reached, so a link cannot be used to read things on this machine or its
network. Web pages with a player are not supported: we do not scrape sites or pass logins.
"""

import ipaddress
import socket
from collections.abc import Callable, Iterator
from pathlib import PurePosixPath
from urllib.parse import unquote, urljoin, urlsplit

import httpx

from app.errors import AppError

MAX_REDIRECTS = 5


def _refuse(message: str) -> AppError:
    return AppError("link_refused", message, 422)


def _public(address: str) -> bool:
    return ipaddress.ip_address(address.split("%")[0]).is_global


def check_link(url: str, resolve: Callable = socket.getaddrinfo) -> None:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise _refuse("Enter a link that starts with http:// or https://.")
    try:
        found = resolve(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM)
    except (OSError, ValueError) as exc:
        raise _refuse("That address could not be found.") from exc
    if not found or not all(_public(item[4][0]) for item in found):
        raise _refuse("That link points to a private address.")


def fetch(
    url: str,
    types: dict[str, str],
    client: httpx.Client | None = None,
    check: Callable[[str], None] = check_link,
) -> Iterator[tuple[str, Iterator[bytes]]]:
    """Yield the file's name and its bytes, once."""
    # No proxy from the environment: the address that is checked must be the one connected to.
    http = client or httpx.Client(timeout=30, trust_env=False)
    try:
        for _ in range(MAX_REDIRECTS + 1):
            check(url)
            with http.stream("GET", url, follow_redirects=False) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers.get("location", ""))
                    continue
                stream = response.extensions.get("network_stream")
                peer = stream.get_extra_info("server_addr") if stream else None
                if peer and not _public(peer[0]):
                    raise _refuse("That link points to a private address.")
                if not response.is_success:
                    raise _refuse(f"The site answered with an error ({response.status_code}).")
                yield (
                    _name(url, response.headers.get("content-type", ""), types),
                    (response.iter_bytes(1 << 20)),
                )
                return
        raise _refuse("The link redirects too many times.")
    except httpx.HTTPError as exc:
        raise _refuse("The file could not be downloaded.") from exc
    finally:
        if client is None:
            http.close()


def _name(url: str, content_type: str, types: dict[str, str]) -> str:
    path = PurePosixPath(unquote(urlsplit(url).path))
    if path.suffix.lower() in types:
        return path.name
    content_type = content_type.split(";")[0].strip().lower()
    for suffix, mime in types.items():
        if mime == content_type:
            return (path.stem or "download") + suffix
    raise _refuse(
        "That link is not a video, audio, or image file. Web pages with a player are not "
        "supported, except YouTube."
    )
