"""Offline, explicitly scoped GitHub PR snapshot reporting (no credentials or I/O to APIs)."""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MAX_BYTES = 2 * 1024 * 1024
REPO = re.compile(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}")
SHA = re.compile(r"[0-9a-f]{40}")
STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
STATES = ("failure", "pending", "unknown", "observed_success")


class SnapshotError(ValueError):
    """Invalid input; deliberately does not echo private input values."""


def _object(value: object, keys: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != set(keys.split()):
        raise SnapshotError("unexpected snapshot fields")
    return value


def _array(value: object, limit: int) -> list[Any]:
    if not isinstance(value, list) or len(value) > limit:
        raise SnapshotError("invalid snapshot array")
    return value


def _integer(value: object, minimum: int = 1) -> int:
    if type(value) is not int or not minimum <= value <= 2**63 - 1:
        raise SnapshotError("invalid snapshot integer")
    return value


def _choice(value: object, choices: tuple[str, ...]) -> str:
    if not isinstance(value, str) or value not in choices:
        raise SnapshotError("invalid snapshot enum")
    return value


def _boolean(value: object, *, nullable: bool = False) -> bool | None:
    if value is None and nullable:
        return None
    if type(value) is not bool:
        raise SnapshotError("invalid snapshot boolean")
    return value


def _sha(value: object) -> str:
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise SnapshotError("invalid commit SHA")
    return value


def _time(value: object) -> datetime:
    if not isinstance(value, str) or not STAMP.fullmatch(value):
        raise SnapshotError("expected UTC timestamp")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except ValueError:
        raise SnapshotError("invalid UTC timestamp") from None


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise SnapshotError("duplicate JSON key")
        result[key] = value
    return result


def _ci(value: object, head: str) -> tuple[str, int | None, int | None]:
    """Return observed state, run records and distinct latest workflow records."""
    if value is None:
        return "unknown", None, None
    ci = _object(value, "head_sha runs")
    ci_head = _sha(ci["head_sha"])
    runs = _array(ci["runs"], 1000)
    latest: dict[int, tuple[int, str]] = {}
    ids: set[int] = set()
    keys: set[tuple[int, int]] = set()
    for value in runs:
        run = _object(value, "workflow_id run_id run_number status")
        workflow = _integer(run["workflow_id"])
        run_id = _integer(run["run_id"])
        number = _integer(run["run_number"])
        status = _choice(run["status"], ("success", "failure", "pending", "other"))
        if run_id in ids or (workflow, number) in keys:
            raise SnapshotError("duplicate workflow run")
        ids.add(run_id)
        keys.add((workflow, number))
        previous = latest.get(workflow)
        if previous is None or number > previous[0]:
            latest[workflow] = (number, status)
    if ci_head != head:
        return "unknown", None, None
    states = {status for _, status in latest.values()}
    if "failure" in states:
        state = "failure"
    elif "pending" in states:
        state = "pending"
    elif states == {"success"}:
        state = "observed_success"
    else:
        state = "unknown"
    return state, len(runs), len(latest)


def _evidence(value: object, head: str) -> tuple[str, bool | None]:
    if value is None:
        return "unknown", None
    evidence = _object(value, "head_sha formal rollout_blocked")
    evidence_head = _sha(evidence["head_sha"])
    formal = _choice(evidence["formal"], ("reported_pass", "reported_fail", "unknown"))
    blocker = _boolean(evidence["rollout_blocked"], nullable=True)
    return (formal, blocker) if evidence_head == head else ("unknown", None)


def _summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    states = Counter(row["ci_state"] for row in rows)
    measured = [row for row in rows if row["workflow_runs"] is not None]
    return {
        "open_prs": len(rows),
        "drafts": sum(row["draft"] for row in rows),
        "dependabot": sum(row["actor"] == "dependabot" for row in rows),
        "ci_states": {state: states[state] for state in STATES},
        "ci_measured_prs": len(measured),
        "workflow_runs": sum(row["workflow_runs"] for row in measured) if measured else None,
        "latest_workflows": sum(row["latest_workflows"] for row in measured) if measured else None,
        "reported_formal_pass": sum(row["formal"] == "reported_pass" for row in rows),
        "reported_formal_fail": sum(row["formal"] == "reported_fail" for row in rows),
        "formal_unknown": sum(row["formal"] == "unknown" for row in rows),
        "rollout_blocked": sum(row["rollout_blocked"] is True for row in rows),
        "rollout_unknown": sum(row["rollout_blocked"] is None for row in rows),
    }


def snapshot_report(value: object) -> dict[str, Any]:
    """Validate every row before returning an aggregate; unknown is not zero or pass."""
    root = _object(value, "schema_version source as_of repositories")
    if _integer(root["schema_version"]) != 1:
        raise SnapshotError("unsupported snapshot version")
    source = _choice(root["source"], ("synthetic", "github_snapshot"))
    as_of = _time(root["as_of"])
    names: set[str] = set()
    all_rows: list[dict[str, Any]] = []
    repositories: list[dict[str, Any]] = []
    for value in _array(root["repositories"], 100):
        repo = _object(value, "repository coverage pull_requests")
        name = repo["repository"]
        if not isinstance(name, str) or not REPO.fullmatch(name) or name.lower() in names:
            raise SnapshotError("invalid or duplicate repository")
        names.add(name.lower())
        coverage = _choice(repo["coverage"], ("complete", "partial"))
        numbers: set[int] = set()
        rows: list[dict[str, Any]] = []
        for value in _array(repo["pull_requests"], 1000):
            pr = _object(
                value, "number created_at head_sha draft mergeable actor changed_files ci evidence",
            )
            number = _integer(pr["number"])
            if number in numbers:
                raise SnapshotError("duplicate pull request")
            numbers.add(number)
            created = _time(pr["created_at"])
            if created > as_of:
                raise SnapshotError("PR created after snapshot")
            head = _sha(pr["head_sha"])
            state, runs, latest = _ci(pr["ci"], head)
            formal, blocker = _evidence(pr["evidence"], head)
            rows.append({
                "repository": name, "number": number, "age_days": (as_of - created).days,
                "head_sha": head, "draft": _boolean(pr["draft"]),
                "mergeable": _boolean(pr["mergeable"], nullable=True),
                "actor": _choice(pr["actor"], ("dependabot", "other", "unknown")),
                "changed_files": (None if pr["changed_files"] is None
                                  else _integer(pr["changed_files"], 0)),
                "ci_state": state, "workflow_runs": runs, "latest_workflows": latest,
                "formal": formal, "rollout_blocked": blocker,
            })
            if len(all_rows) + len(rows) > 10000:
                raise SnapshotError("too many pull requests")
        repositories.append({"repository": name, "coverage": coverage, **_summary(rows)})
        all_rows.extend(rows)
    # Explicit triage order, never an automatic merge/deploy authorization.
    all_rows.sort(key=lambda row: (
        row["rollout_blocked"] is not True, row["ci_state"] != "failure",
        row["draft"], -row["age_days"], row["repository"].lower(), row["number"],
    ))
    repositories.sort(key=lambda row: (-row["open_prs"], row["repository"].lower()))
    return {
        "schema_version": 1, "source": source, "as_of": root["as_of"],
        "total": _summary(all_rows), "repositories": repositories, "pull_requests": all_rows,
    }


def load_snapshot(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise SnapshotError("snapshot must be a regular file")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise SnapshotError("snapshot exceeds size limit")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs)
    except (ValueError, RecursionError):
        raise SnapshotError("invalid snapshot JSON") from None
    return snapshot_report(value)


def render_engineering(report: dict[str, Any] | None) -> str:
    """Render only the local report, with all dynamic text escaped."""
    from html import escape

    if report is None:
        return '<p class="note">Thêm --engineering-file để đọc snapshot PR cục bộ.</p>'

    def cell(value: object) -> str:
        if value is None:
            return "Chưa biết"
        if type(value) is bool:
            return "Có" if value else "Không"
        return escape(str(value))

    def table(headers: tuple[str, ...], rows: list[tuple[object, ...]]) -> str:
        heading = "".join(f'<th scope="col">{cell(h)}</th>' for h in headers)
        body = "".join(
            "<tr>" + "".join(f"<td>{cell(value)}</td>" for value in row) + "</tr>"
            for row in rows[:100]
        )
        tail = '<p>Hiển thị 100 hàng đầu.</p>' if len(rows) > 100 else ""
        return (
            '<div class="scroll"><table class="number"><thead><tr>'
            f"{heading}</tr></thead><tbody>{body}</tbody></table></div>{tail}"
        )

    source = {
        "synthetic": "Dữ liệu PR giả lập",
        "github_snapshot": "Snapshot GitHub do người dùng cung cấp",
    }[report["source"]]
    labels = {
        "failure": "Có lỗi CI", "pending": "Đang chạy/chờ", "unknown": "Chưa biết",
        "observed_success": "Các workflow quan sát được đạt",
    }
    formal = {
        "reported_pass": "Báo cáo đạt", "reported_fail": "Báo cáo lỗi", "unknown": "Chưa biết",
    }
    coverage = {"complete": "Đầy đủ theo khai báo", "partial": "Mẫu chưa đầy đủ"}
    total = report["total"]
    cards = "".join(
        f'<div class="card"><small>{cell(label)}</small><strong>{cell(value)}</strong></div>'
        for label, value in (
            ("PR đang mở trong mẫu", total["open_prs"]),
            ("PR có lỗi CI", total["ci_states"]["failure"]),
            ("CI chưa biết", total["ci_states"]["unknown"]),
            ("Workflow quan sát gần nhất", total["latest_workflows"]),
        )
    )
    repos = table(
        ("Repository", "Phạm vi", "PR", "Draft", "Dependabot", "Lỗi CI", "CI chưa biết"),
        [(r["repository"], coverage[r["coverage"]], r["open_prs"], r["drafts"], r["dependabot"],
          r["ci_states"]["failure"], r["ci_states"]["unknown"]) for r in report["repositories"]],
    )
    prs = table(
        ("PR", "Tuổi (ngày)", "Tệp", "Draft", "CI trên HEAD", "Mergeable", "Formal", "Blocker"),
        [(f'{r["repository"]}#{r["number"]}', r["age_days"], r["changed_files"], r["draft"],
          labels[r["ci_state"]], r["mergeable"], formal[r["formal"]], r["rollout_blocked"])
         for r in report["pull_requests"]],
    )
    return (
        f'<p class="note">{cell(source)} · {cell(report["as_of"])} · '
        'Phạm vi độc lập với token/cost và không phải kiểm tra required checks.</p>'
        f'<div class="cards">{cards}</div>{repos}<h3>Danh sách ưu tiên xem xét</h3>{prs}'
        '<p class="note">Blocker được khai báo, lỗi CI, PR không draft, tuổi giảm dần. '
        'Không xác nhận quyền merge/deploy. Không suy ra chi phí hoặc thời gian người thật.</p>'
    )
