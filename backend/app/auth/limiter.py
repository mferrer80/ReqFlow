from __future__ import annotations

import ipaddress
import math
from collections import defaultdict, deque
from datetime import datetime, timedelta
from threading import Lock

from fastapi import Request

from app.core.config import settings


def client_address(request: Request) -> str:
    peer_text = request.client.host if request.client else "unknown"
    try:
        peer = ipaddress.ip_address(peer_text)
    except ValueError:
        return peer_text

    if not any(peer in network for network in settings.trusted_proxies):
        return peer.compressed

    forwarded = request.headers.get("x-forwarded-for", "")
    try:
        chain = [ipaddress.ip_address(item.strip()) for item in forwarded.split(",") if item.strip()]
    except ValueError:
        return peer.compressed
    if not chain:
        return peer.compressed

    # Only a trusted peer can supply X-Forwarded-For. Walk from the peer inward
    # and stop at the first address that is not itself a trusted proxy.
    chain.append(peer)
    for address in reversed(chain):
        if not any(address in network for network in settings.trusted_proxies):
            return address.compressed
    return chain[0].compressed


class AddressRateLimiter:
    """One-process sliding-window limit, suitable for the single local API instance."""

    def __init__(self, limit: int, window_seconds: int = 60) -> None:
        self.limit = limit
        self.window = timedelta(seconds=window_seconds)
        self._requests: dict[str, deque[datetime]] = defaultdict(deque)
        self._lock = Lock()

    def consume(self, address: str, now: datetime) -> tuple[bool, int]:
        cutoff = now - self.window
        with self._lock:
            events = self._requests[address]
            while events and events[0] <= cutoff:
                events.popleft()

            if len(events) >= self.limit:
                retry_after = max(1, math.ceil((events[0] + self.window - now).total_seconds()))
                return False, retry_after

            events.append(now)
            if len(self._requests) > 8192:
                stale_addresses = [
                    key
                    for key, address_events in self._requests.items()
                    if not address_events or address_events[-1] <= cutoff
                ]
                for key in stale_addresses:
                    self._requests.pop(key, None)
            return True, 0
