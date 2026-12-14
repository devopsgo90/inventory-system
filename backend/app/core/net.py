"""Client address helpers."""

from __future__ import annotations

import ipaddress

from fastapi import Request


def client_ip(request: Request | None) -> str | None:
    """Best-effort dotted IP for INET columns; None for non-IP hosts.

    Test clients (``testclient``) and unix sockets must not break inserts.
    """
    if request is None or request.client is None:
        return None
    host = request.client.host
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        return None
