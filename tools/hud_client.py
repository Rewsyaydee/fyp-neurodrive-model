#!/usr/bin/env python3
"""Small JSON-over-HTTP helper shared by the HUD tools.

Kept dependency-free (urllib) so the overlay can talk to the local Flask
server even if `requests` is not installed.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Dict, Optional, Tuple


def http_json(
    url: str,
    payload: Optional[Dict[str, Any]] = None,
    timeout: float = 3.0,
) -> Tuple[int, Dict[str, Any]]:
    """Return ``(status, parsed_body)``; status 0 means the request failed."""
    data = None
    headers: Dict[str, str] = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method="POST" if data is not None else "GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", "replace")
            return int(response.status), (json.loads(body) if body else {})
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(body) if body else {}
        except Exception:
            parsed = {"error": body}
        return int(exc.code), parsed
    except Exception as exc:
        return 0, {"error": str(exc)}
