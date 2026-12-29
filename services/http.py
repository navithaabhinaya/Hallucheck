"""
Outgoing HTTP.

- get_json / get_text: fixed, trusted services (Crossref, arXiv, doi.org).
- fetch_public_url: addresses found in a document, which anyone could have
  written. It refuses every address that is not on the public internet, checks
  again after each redirect, and connects to the exact address it checked, so
  a DNS name cannot change its answer in between.
"""

import ipaddress
import socket
import time
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urljoin, urlsplit

import requests
import urllib3

USER_AGENT = "HalluCheck (local verification tool)"
TIMEOUT_SECONDS = 10
RETRY_DELAYS = (1, 3)  # Crossref and arXiv ask clients to slow down now and then
MAX_REDIRECTS = 5
MAX_BYTES = 200_000


class LookupFailed(Exception):
    """We could not find out. Never means that something does not exist."""


class BlockedAddress(Exception):
    """The URL points somewhere HalluCheck must not connect to."""


def _get(url: str, params: Optional[dict]) -> Optional[requests.Response]:
    """The response, or None for a genuine 404."""
    for delay in (*RETRY_DELAYS, None):
        try:
            response = requests.get(url, params=params, timeout=TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT})
        except requests.RequestException as e:
            raise LookupFailed(f"no answer ({type(e).__name__})") from e
        if delay is None or response.status_code not in (429, 500, 502, 503, 504):
            break
        time.sleep(delay)
    if response.status_code == 404:
        return None
    if response.status_code != 200:
        raise LookupFailed(f"HTTP {response.status_code}")
    return response


def get_json(url: str, params: Optional[dict] = None) -> Optional[dict]:
    response = _get(url, params)
    try:
        return response.json() if response is not None else None
    except ValueError as e:
        raise LookupFailed("the answer was not JSON") from e


def get_text(url: str, params: Optional[dict] = None) -> Optional[str]:
    response = _get(url, params)
    return response.text if response is not None else None


@dataclass
class Page:
    status: int
    text: str
    url: str


def _public_address(host: str, port: int) -> str:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as e:
        raise LookupFailed(f"the host name '{host}' could not be resolved") from e
    addresses = [ipaddress.ip_address(info[4][0].split("%")[0]) for info in infos]
    for address in addresses:
        mapped = getattr(address, "ipv4_mapped", None) or address
        # is_global is False for private, loopback, link-local and reserved ranges.
        if not mapped.is_global or mapped.is_multicast:
            raise BlockedAddress(f"'{host}' is not a public internet address")
    return str(addresses[0])


def fetch_public_url(url: str) -> Page:
    for _ in range(MAX_REDIRECTS + 1):
        try:
            parts = urlsplit(url)
            port = parts.port or {"http": 80, "https": 443}.get(parts.scheme)
        except ValueError as e:
            raise BlockedAddress("the URL is malformed") from e
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise BlockedAddress("only http and https URLs are checked")
        if port not in (80, 443):
            raise BlockedAddress(f"port {port} is not a standard web port")

        address = _public_address(parts.hostname, port)
        options = {"timeout": urllib3.Timeout(TIMEOUT_SECONDS), "retries": False}
        if parts.scheme == "https":
            pool = urllib3.HTTPSConnectionPool(address, port, server_hostname=parts.hostname,
                                               assert_hostname=parts.hostname, **options)
        else:
            pool = urllib3.HTTPConnectionPool(address, port, **options)
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        try:
            with pool:
                response = pool.request("GET", path, redirect=False, preload_content=False,
                                        headers={"Host": parts.netloc.rpartition("@")[2], "User-Agent": USER_AGENT})
                try:
                    location = response.headers.get("Location")
                    if response.status in (301, 302, 303, 307, 308) and location:
                        url = urljoin(url, location)
                        continue
                    body = response.read(MAX_BYTES, decode_content=True)
                    return Page(response.status, body.decode("utf-8", errors="replace"), url)
                finally:
                    response.close()
        except urllib3.exceptions.HTTPError as e:
            raise LookupFailed(f"no answer ({type(e).__name__})") from e
    raise LookupFailed("too many redirects")
