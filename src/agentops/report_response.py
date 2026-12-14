"""Limit central report diagnostics to operator-safe codes."""

from typing import Any

import httpx


class ReportUnavailable(ValueError):
    """An operator-safe error from the central report request."""


def report_json(response: httpx.Response) -> dict[str, Any]:
    if not response.is_success:
        raise ReportUnavailable(f"report_http_{response.status_code}")
    try:
        body = response.json()
    except ValueError:
        raise ReportUnavailable("report_invalid_response") from None
    if not isinstance(body, dict):
        raise ReportUnavailable("report_invalid_response")
    return body
