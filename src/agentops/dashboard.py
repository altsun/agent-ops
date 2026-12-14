"""Read-only Agent Ops dashboard for the owner's loopback browser."""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Literal, cast

Group = Literal["model", "project", "day"]
GROUP_LABELS: dict[Group, str] = {"model": "Model", "project": "Dự án", "day": "Ngày"}
UNKNOWN = "Chưa biết"
COUNT = re.compile(r"[0-9]{1,24}")
AMOUNT = re.compile(r"[0-9]{1,30}(?:\.[0-9]{1,24})?")
TICKET = re.compile(r"[0-9a-f]{64}")

STYLE = """*{box-sizing:border-box}body{margin:0;background:#f3f7f6;color:#152c30;
font:16px/1.55 system-ui,sans-serif}main{max-width:1120px;margin:auto;padding:28px 18px}
header{background:#103339;color:#fff;padding:28px;border-radius:20px}h1{margin:4px 0;
font-size:clamp(1.65rem,5vw,2.65rem);line-height:1.1}header p{margin:8px 0;color:#e1edee}
.kicker{letter-spacing:.08em;font-size:.82rem;font-weight:650}.cards{display:grid;
grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:16px 0}
.card,section{background:#fff;border:1px solid #ccdad8;border-radius:16px;padding:14px 17px}
.card strong{display:block;font-size:1.35rem;overflow-wrap:anywhere}small,.note{color:#465c5f}
nav{display:flex;gap:8px;flex-wrap:wrap;margin:16px 0}a{color:#09484b;text-decoration:none;
border:1px solid #b7ccca;padding:7px 13px;border-radius:10px;background:#fff}
a[aria-current]{color:#fff;background:#12605f;border-color:#12605f}a:focus-visible{
outline:3px solid #bd7e20;outline-offset:3px}section{margin:14px 0}h2{margin:0 0 6px}
.scroll{overflow:auto}table{width:100%;border-collapse:collapse;text-align:left}
th,td{padding:8px 10px;border-bottom:1px solid #dce6e4;vertical-align:top}
td:not(:first-child),th:not(:first-child){text-align:right}td:first-child{overflow-wrap:anywhere}
.brand{color:#bae5da}footer{margin-top:16px}meter{width:100%;min-width:72px;display:block;
accent-color:#137c78}.number{font-variant-numeric:tabular-nums}"""
_STYLE_HASH = base64.b64encode(hashlib.sha256(STYLE.encode()).digest()).decode()


@dataclass(frozen=True, slots=True)
class DashboardData:
    usage: dict[str, Any]
    costs: dict[str, Any]
    project_names: dict[str, str] = field(default_factory=dict)
    review: dict[str, Any] | None = None
    synthetic: bool = False
    engineering: dict[str, Any] | None = None
    engineering_unavailable: bool = False


_ENGINEERING_UNAVAILABLE = "Không đọc được ảnh chụp PR. Các báo cáo khác vẫn hiển thị."


def with_engineering_snapshot(data: DashboardData, path: Path | None) -> DashboardData:
    """Isolate local snapshot input failures from the core dashboard."""
    from agentops.engineering import SnapshotError, load_snapshot

    if path is None:
        return replace(data, engineering=None, engineering_unavailable=False)
    try:
        engineering = load_snapshot(path)
    except (SnapshotError, OSError):
        return replace(data, engineering=None, engineering_unavailable=True)
    return replace(data, engineering=engineering, engineering_unavailable=False)


def select_group(
    target: str, *, expected_host: str, ticket: str, host: Sequence[str],
    origin: Sequence[str] = (), fetch_site: Sequence[str] = (),
) -> Group | None:
    """Authorize only the owner tab's GET path and a known view, for exact loopback Host."""
    if not TICKET.fullmatch(ticket) or list(host) != [expected_host]:
        return None
    if origin and list(origin) != [f"http://{expected_host}"]:
        return None
    if fetch_site and list(fetch_site) not in (["none"], ["same-origin"]):
        return None
    path, separator, query = target.partition("?")
    if not hmac.compare_digest(path.encode("utf-8"), f"/{ticket}/".encode()):
        return None
    if not separator:
        return "model"
    for group in GROUP_LABELS:
        if query == f"group={group}":
            return group
    return None


def _count(value: object) -> int | None:
    if type(value) is int and 0 <= value < 10**24:
        return value
    if isinstance(value, str) and COUNT.fullmatch(value):
        return int(value)
    return None


def _number(value: object) -> str:
    parsed = _count(value)
    return f"{parsed:,}" if parsed is not None else UNKNOWN


def _text(value: object) -> str:
    return escape(value[:240]) if isinstance(value, str) and value else UNKNOWN


def _rows(report: dict[str, Any]) -> list[dict[str, Any]]:
    rows = report.get("rows")
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("invalid dashboard report")
    return cast(list[dict[str, Any]], rows)


def _known_sum(rows: Sequence[dict[str, Any]], key: str) -> int | None:
    values = [n for row in rows if (n := _count(row.get(key))) is not None]
    return sum(values) if values else None


def _label(row: dict[str, Any], data: DashboardData, group: Group) -> str:
    key = row.get("group_key")
    if group == "project":
        return _text(data.project_names.get(key)) if isinstance(key, str) else UNKNOWN
    return _text(key)


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    if not rows:
        return '<p class="note">Không có dữ liệu trong khoảng thời gian này.</p>'
    headings = "".join(f'<th scope="col">{escape(label)}</th>' for label in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows
    )
    return (
        '<div class="scroll"><table class="number"><thead><tr>'
        f"{headings}</tr></thead><tbody>{body}</tbody></table></div>"
    )


def _usage(data: DashboardData, group: Group) -> str:
    rows = _rows(data.usage)
    limit = max((int(n) for row in rows if (n := _count(row.get("usage_events")))), default=1)
    display_rows = []
    for row in rows[:100]:
        total = _count(row.get("usage_events"))
        chart = (
            f'<meter aria-label="Lượt gọi" min="0" max="{limit}" value="{total}"></meter>'
            if total is not None else ""
        )
        display_rows.append((
            _label(row, data, group), _number(total) + chart,
            _number(row.get("usage_available_events")), _number(row.get("input_tokens")),
            _number(row.get("output_tokens")), _number(row.get("cached_input_tokens")),
        ))
    table = _table(
        (GROUP_LABELS[group], "Lượt gọi", "Có usage", "Token vào", "Token ra", "Đọc cache"),
        display_rows,
    )
    return table + ('<p>Hiển thị 100 hàng đầu.</p>' if len(rows) > 100 else "")


def _costs(data: DashboardData, group: Group) -> str:
    rows = _rows(data.costs)
    result = []
    for row in rows[:100]:
        amount = row.get("known_amount")
        currency = _text(row.get("currency"))
        shown = (
            f"{escape(amount)} {currency}"
            if isinstance(amount, str) and AMOUNT.fullmatch(amount) else UNKNOWN
        )
        result.append((
            _label(row, data, group), shown,
            _number(row.get("priced_events")), _number(row.get("unpriced_events")),
        ))
    table = _table((GROUP_LABELS[group], "Phần đã có giá", "Có giá", "Chưa có giá"), result)
    return table + ('<p>Hiển thị 100 hàng đầu.</p>' if len(rows) > 100 else "")


def _reviews(report: dict[str, Any] | None) -> str:
    if report is None:
        return '<p class="note">Thêm --review-file để xem mẫu review PR cục bộ.</p>'
    cohorts = report.get("cohorts")
    if not isinstance(cohorts, list) or not all(isinstance(row, dict) for row in cohorts):
        raise ValueError("invalid review report")
    rows = []
    for row in cohorts[:100]:
        value = row.get("median_active_review_seconds")
        seconds = (
            f"{value:g} giây"
            if type(value) in (int, float) and 0 <= value <= 604_800 else UNKNOWN
        )
        required = _count(row.get("rework_required"))
        known = _count(row.get("rework_known"))
        rework = f"{required}/{known}" if required is not None and known else UNKNOWN
        rows.append((
            _text(row.get("workflow")), _text(row.get("change_kind")),
            _text(row.get("size")), seconds, _number(row.get("active_time_measured")), rework,
        ))
    return _table(("Công cụ", "Loại việc", "Cỡ PR", "Review trung vị", "Có đo", "Cần sửa"), rows)


def render_dashboard(data: DashboardData, group: Group) -> str:
    from agentops.engineering import render_engineering

    engineering = (f'<p class="note">{_ENGINEERING_UNAVAILABLE}</p>' if data.engineering_unavailable
                   else render_engineering(data.engineering))

    usage = _rows(data.usage)
    if data.usage.get("metric") != "usage" or data.costs.get("metric") != "api_equivalent":
        raise ValueError("unexpected dashboard report metric")
    window = ("from", "to", "timezone")
    if any(
        not isinstance(data.usage.get(k), str) or data.usage[k] != data.costs.get(k)
        for k in window
    ):
        raise ValueError("report windows do not match")
    tabs = []
    for key, label in GROUP_LABELS.items():
        current = ' aria-current="page"' if group == key else ""
        tabs.append(f'<a href="?group={key}"{current}>{label}</a>')
    cards = []
    for metric_key, label in (
        ("usage_events", "Lượt gọi đã nhận"), ("usage_available_events", "Có cả input và output"),
        ("input_tokens", "Token vào đã biết"), ("output_tokens", "Token ra đã biết"),
    ):
        value = _number(_known_sum(usage, metric_key))
        cards.append(f'<div class="card"><small>{label}</small><strong>{value}</strong></div>')
    source = (
        "Dữ liệu giả lập · token/cost" if data.synthetic else "Riêng tư · token/cost đã nhận"
    )
    dates = " → ".join(_text(data.usage[key]) for key in ("from", "to"))
    zone = _text(data.usage["timezone"])
    return f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport"
content="width=device-width, initial-scale=1"><title>Agent Ops · Dashboard</title>
<style>{STYLE}</style></head><body><main>
<header><div class="kicker brand">AGENT OPS / {source}</div>
<h1>Theo dõi hoạt động agent</h1><p>{dates} · {zone} · Không gồm mốc cuối</p></header>
<nav aria-label="Phân nhóm">{''.join(tabs)}</nav>
<div class="cards">{''.join(cards)}</div>
<section><h2>Token và lượt dùng</h2><p class="note">Token chỉ cộng phần đã biết.</p>
{_usage(data, group)}</section>
<section><h2>Chi phí API quy đổi</h2><p class="note">Không phải số tiền subscription thực trả.
Các hàng có giá và chưa có giá thuộc báo cáo quy đổi, không phải toàn bộ lượt dùng.</p>
{_costs(data, group)}</section>
<section><h2>Công review PR</h2><p class="note">Thời gian người thật review, chỉ từ mẫu đã đo.</p>
{_reviews(data.review)}</section>
<section><h2>Engineering Intelligence · GitHub PR</h2>
{engineering}</section>
<footer class="note">Agent Ops · Chỉ đọc · Tải lại trang để lấy số liệu mới.</footer>
</main></body></html>"""


def demo_data(group: Group) -> DashboardData:
    # Synthetic data is identified outside the production-shaped reports.
    labels = {
        "model": ("Model A", "Model B"),
        "project": ("demo-web", "demo-backend"),
        "day": ("2026-11-03", "2026-11-04"),
    }[group]
    totals = {"from": "2026-11-01", "to": "2026-12-01", "timezone": "Asia/Ho_Chi_Minh"}
    usage = {"metric": "usage", **totals, "rows": [
        {"group_key": labels[0], "usage_events": "124", "usage_available_events": "120",
         "input_tokens": "326500", "output_tokens": "43870", "cached_input_tokens": "102500"},
        {"group_key": labels[1], "usage_events": "46", "usage_available_events": "42",
         "input_tokens": "96480", "output_tokens": "22900", "cached_input_tokens": None},
    ]}
    costs = {"metric": "api_equivalent", **totals, "rows": [
        {"group_key": labels[0], "priced_events": "120", "unpriced_events": "4",
         "known_amount": "3.4605", "currency": "USD"},
        {"group_key": labels[1], "priced_events": "0", "unpriced_events": "46",
         "known_amount": None, "currency": "USD"},
    ]}
    review = {"cohorts": [
        {"workflow": "codex", "change_kind": "fix", "size": "small",
         "median_active_review_seconds": 600, "active_time_measured": 2,
         "rework_required": 1, "rework_known": 2},
        {"workflow": "manual", "change_kind": "fix", "size": "small",
         "median_active_review_seconds": 840, "active_time_measured": 1,
         "rework_required": 0, "rework_known": 1},
    ]}
    return DashboardData(usage, costs, {x: x for x in labels}, review, synthetic=True)


Loader = Callable[[Group], DashboardData]


def _handler(loader: Loader, ticket: str) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            # A request URL contains an access ticket. Never echo it to HTTP logs.
            return

        def _send(self, status: int, body: bytes, *, html: bool = False) -> None:
            content_type = "text/html" if html else "text/plain"
            self.send_response(status)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", (
                f"default-src 'none'; style-src 'sha256-{_STYLE_HASH}'; "
                "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
            ))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            server = cast(ThreadingHTTPServer, self.server)
            host = f"127.0.0.1:{server.server_port}"
            group = select_group(
                self.requestline.split()[1], expected_host=host, ticket=ticket,
                host=self.headers.get_all("Host") or [],
                origin=self.headers.get_all("Origin") or [],
                fetch_site=self.headers.get_all("Sec-Fetch-Site") or [],
            )
            if group is None:
                self._send(404, b"Not found")
                return
            try:
                page = render_dashboard(loader(group), group).encode("utf-8")
            except Exception:
                self._send(503, b"Dashboard data unavailable; check the local configuration.")
                return
            self._send(200, page, html=True)

        def do_HEAD(self) -> None:
            self.send_response(405)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

        def do_POST(self) -> None:
            self._send(405, b"Method not allowed")

    return Handler


def create_dashboard_server(
    loader: Loader, port: int = 0,
) -> tuple[ThreadingHTTPServer, str]:
    """Bind only IPv4 loopback. A fresh private URL is valid per launched process."""
    ticket = secrets.token_hex(32)
    server = ThreadingHTTPServer(("127.0.0.1", port), _handler(loader, ticket))
    return server, f"http://127.0.0.1:{server.server_port}/{ticket}/"
