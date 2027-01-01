import csv
import io
import json
import re
import subprocess
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import typer
import yaml
from rich.cells import cell_len

from agentops.report_response import ReportUnavailable, report_json
from agentops.settings import Settings, data_root, load_settings, save_settings, token
from agentops.storage import Outbox
from agentops.transport import sync_once

app = typer.Typer(no_args_is_help=True, pretty_exceptions_show_locals=False)
telemetry = typer.Typer(no_args_is_help=True)
app.add_typer(telemetry, name="telemetry")
config = typer.Typer(no_args_is_help=True)
app.add_typer(config, name="config")
catalog = typer.Typer(no_args_is_help=True)
app.add_typer(catalog, name="catalog")
hooks = typer.Typer(no_args_is_help=True)
scheduler = typer.Typer(no_args_is_help=True)
app.add_typer(hooks, name="hooks")
app.add_typer(scheduler, name="scheduler")
pricing = typer.Typer(no_args_is_help=True)
expenses = typer.Typer(no_args_is_help=True)
budget = typer.Typer(no_args_is_help=True)
app.add_typer(pricing, name="pricing")
app.add_typer(expenses, name="expenses")
app.add_typer(budget, name="budget")


def admin_import(kind: str, path: Path, dry_run: bool) -> None:
    from agentops.management import import_file
    try:
        typer.echo(json.dumps(import_file(kind, path, dry_run)))
    except (ValueError, OSError, httpx.HTTPError):
        raise typer.BadParameter("Import failed; check schema, admin key and API status") from None


@pricing.command("import")
def pricing_import(path: Path, dry_run: bool = True) -> None:
    admin_import("pricing", path, dry_run)


@pricing.command("import-deepseek")
def pricing_import_deepseek(path: Path, dry_run: bool = True) -> None:
    """Validate/import a reviewed DeepSeek scheduled-rate catalog (admin)."""
    admin_import("deepseek-pricing", path, dry_run)


@pricing.command("declare-deepseek-billing")
def pricing_declare_deepseek_billing(path: Path, dry_run: bool = True) -> None:
    """Declare that already-captured DeepSeek usage in a project was api_metered."""
    admin_import("deepseek-billing", path, dry_run)


@expenses.command("import")
def expenses_import(path: Path, dry_run: bool = True) -> None:
    admin_import("expenses", path, dry_run)


@budget.command("import")
def budget_import(path: Path, dry_run: bool = True) -> None:
    admin_import("budgets", path, dry_run)


@budget.command("status")
def budget_status() -> None:
    from agentops.management import read_report
    typer.echo(json.dumps(read_report("/v1/budgets/status")))


@expenses.command("report")
def expenses_report(start: Annotated[str, typer.Option("--from")],
                    end: Annotated[str, typer.Option("--to")]) -> None:
    from agentops.management import read_report
    typer.echo(json.dumps(read_report("/v1/expenses", {"from": start, "to": end})))


@app.command("review-report")
def local_review_report(path: Path) -> None:
    """Summarize manual PR review samples without credentials or network access."""
    from agentops.review_metrics import ReviewInputError, review_report

    try:
        result = review_report(path)
    except ReviewInputError as error:
        raise typer.BadParameter(str(error)) from None
    except OSError:
        raise typer.BadParameter("cannot read review sample") from None
    typer.echo(json.dumps(result))


@app.command("engineering-report")
def local_engineering_report(path: Path) -> None:
    """Summarize a local PR snapshot without credentials or network access."""
    from agentops.engineering import SnapshotError, load_snapshot

    try:
        result = load_snapshot(path)
    except SnapshotError as error:
        raise typer.BadParameter(str(error)) from None
    except OSError:
        raise typer.BadParameter("cannot read engineering snapshot") from None
    typer.echo(json.dumps(result))


@app.command()
def dashboard(
    live: bool = False,
    port: Annotated[int, typer.Option(min=0, max=65535)] = 0,
    start: Annotated[str | None, typer.Option("--from")] = None,
    end: Annotated[str | None, typer.Option("--to")] = None,
    timezone: str = "Asia/Ho_Chi_Minh",
    review_file: Path | None = None,
    engineering_file: Path | None = None,
) -> None:
    """Serve a read-only local dashboard; default to synthetic demo data."""
    from agentops.dashboard import (
        DashboardData,
        Group,
        create_dashboard_server,
        demo_data,
        with_engineering_snapshot,
    )
    from agentops.review_metrics import review_report

    if not live and (start is not None or end is not None or review_file is not None):
        raise typer.BadParameter("date filters and --review-file require --live")
    if (start is None) != (end is None):
        raise typer.BadParameter("provide both --from and --to")

    def load(group: Group) -> DashboardData:
        if not live:
            return with_engineering_snapshot(demo_data(group), engineering_file)
        usage = report_data("api-equivalent", group, start, end, timezone, "/v1/usage")
        costs = report_data("api-equivalent", group, start, end, timezone, "/v1/costs")
        names: dict[str, str] = {}
        if group == "project":
            from agentops.management import read_report

            names = {p["id"]: p["slug"] for p in read_report("/v1/projects")["rows"]}
        reviews = dict(review_report(review_file)) if review_file is not None else None
        core = DashboardData(usage, costs, names, reviews)
        return with_engineering_snapshot(core, engineering_file)

    try:
        server, url = create_dashboard_server(load, port)
    except OSError:
        raise typer.BadParameter("cannot bind the local dashboard") from None
    with server:
        typer.echo(f"Open privately on this computer: {url}")
        typer.echo("Press Ctrl+C to close. Do not share this URL.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


@app.command("quality")
def quality_report() -> None:
    from agentops.management import read_report
    typer.echo(json.dumps({"central": read_report("/v1/quality"),
                           "local": Outbox(data_root()).status(), "native": "unverified"}))


@app.command("export")
def export_command(output: Path, start: Annotated[str, typer.Option("--from")],
                   end: Annotated[str, typer.Option("--to")]) -> None:
    """Export canonical JSONL with original IDs and print its checksum."""
    from agentops.management import export_events
    typer.echo(json.dumps(export_events(output, start, end)))


@telemetry.command("backup")
def telemetry_backup(output: Path) -> None:
    from agentops.management import backup_local
    backup_local(output)
    typer.echo(json.dumps({"backup": "created"}))


@pricing.command("reprice")
def pricing_reprice(path: Path, dry_run: bool = True) -> None:
    """Submit an explicit, schema-validated operation; retain its ID on retry."""
    from agentops.contract import validator
    if path.stat().st_size > 16384:
        raise typer.BadParameter("request_too_large")
    body = json.loads(path.read_text(encoding="utf-8"))
    if not validator("reprice-request").is_valid(body):
        raise typer.BadParameter("invalid_reprice_request")
    if dry_run:
        typer.echo(json.dumps({"valid": True, "dry_run": True}))
        return
    settings = load_settings(data_root())
    with httpx.Client(timeout=60, follow_redirects=False) as client:
        response = client.post(settings.api_url + "/v1/costs/reprice", json=body,
                               headers={"Authorization": f"Bearer {token(settings, 'admin')}"})
        if response.status_code != 200:
            raise typer.BadParameter(f"reprice_http_{response.status_code}")
        typer.echo(json.dumps(response.json()))


@pricing.command("set-deepseek-status")
def pricing_set_deepseek_status(path: Path, dry_run: bool = True) -> None:
    """Submit an audited rate-version activation/revocation JSON request."""
    from agentops.contract import validator
    if path.stat().st_size > 16384:
        raise typer.BadParameter("request_too_large")
    body = json.loads(path.read_text(encoding="utf-8"))
    if not validator("deepseek-price-activation").is_valid(body):
        raise typer.BadParameter("invalid_deepseek_pricing_activation")
    if dry_run:
        typer.echo(json.dumps({"valid": True, "dry_run": True}))
        return
    settings = load_settings(data_root())
    with httpx.Client(timeout=60, follow_redirects=False) as client:
        response = client.post(settings.api_url + "/v1/pricing/deepseek/status", json=body,
                               headers={"Authorization": f"Bearer {token(settings, 'admin')}"})
        if response.status_code != 200:
            raise typer.BadParameter(f"deepseek_pricing_http_{response.status_code}")
        typer.echo(json.dumps(response.json()))


@hooks.command("probe")
def hooks_probe(executable: Path) -> None:
    from agentops.install_plan import probe
    typer.echo(json.dumps(probe(executable)))


@hooks.command("install")
def hooks_install(codex_home: Path, receiver: Path, dry_run: bool = True) -> None:
    """Preview by default. --no-dry-run explicitly installs into the selected home."""
    from agentops.install_plan import configure_hooks
    typer.echo(json.dumps(configure_hooks(codex_home, receiver, dry_run=dry_run)))


@hooks.command("uninstall")
def hooks_uninstall(codex_home: Path, dry_run: bool = True) -> None:
    from agentops.install_plan import configure_hooks
    typer.echo(json.dumps(configure_hooks(codex_home, uninstall=True, dry_run=dry_run)))


@hooks.command("plan")
def hooks_plan(existing: Path, receiver: Path, output: Path) -> None:
    """Generate a merged hooks.json candidate; does not install or trust hooks."""
    from agentops.install_plan import hook_plan, write_plan
    write_plan(output, json.dumps(hook_plan(existing, receiver), indent=2) + "\n")
    typer.echo("Candidate written. Review compatibility and /hooks trust before installation.")


@scheduler.command("plan")
def scheduler_plan(executable: Path, output: Path) -> None:
    """Generate owner-account Task Scheduler XML; no task registration."""
    from agentops.install_plan import scheduler_xml, write_plan
    write_plan(output, scheduler_xml(executable))
    typer.echo("Task XML written. Registration requires permission and owner-account review.")


@scheduler.command("install")
def scheduler_install(executable: Path, dry_run: bool = True) -> None:
    from agentops.scheduler import manage_task
    settings = load_settings(data_root())
    typer.echo(json.dumps(manage_task("install", settings.device_id, executable, dry_run=dry_run)))


@scheduler.command("status")
def scheduler_status() -> None:
    from agentops.scheduler import manage_task
    settings = load_settings(data_root())
    typer.echo(json.dumps(manage_task("status", settings.device_id, dry_run=False)))


@scheduler.command("uninstall")
def scheduler_uninstall(dry_run: bool = True) -> None:
    from agentops.scheduler import manage_task
    settings = load_settings(data_root())
    typer.echo(json.dumps(manage_task("uninstall", settings.device_id, dry_run=dry_run)))


@scheduler.command("install-dsh")
def scheduler_install_dsh(executable: Path, sessions_root: Path | None = None,
                          data_dir: Path | None = None, node: Path | None = None,
                          dry_run: bool = True) -> None:
    """Install the separate owner-account five-minute DSH import task."""
    from agentops.dsh_import import default_sessions_root
    from agentops.scheduler import manage_dsh_task

    selected_data = (data_dir or data_root()).resolve()
    selected_root = (sessions_root or default_sessions_root()).resolve()
    try:
        settings = load_settings(selected_data)
        result = manage_dsh_task(
            "install", settings.device_id, executable.resolve(),
            sessions_root=selected_root, data_dir=selected_data,
            node=node.resolve() if node is not None else None, dry_run=dry_run)
    except (OSError, ValueError) as error:
        raise typer.BadParameter(str(error)) from None
    typer.echo(json.dumps(result))


@scheduler.command("status-dsh")
def scheduler_status_dsh(data_dir: Path | None = None) -> None:
    from agentops.scheduler import manage_dsh_task
    settings = load_settings((data_dir or data_root()).resolve())
    typer.echo(json.dumps(manage_dsh_task("status", settings.device_id, dry_run=False)))


@scheduler.command("uninstall-dsh")
def scheduler_uninstall_dsh(dry_run: bool = True, data_dir: Path | None = None) -> None:
    from agentops.scheduler import manage_dsh_task
    settings = load_settings((data_dir or data_root()).resolve())
    typer.echo(json.dumps(manage_dsh_task(
        "uninstall", settings.device_id, dry_run=dry_run)))


@config.command("sync")
@app.command("sync")
def config_sync(catalog: Path, project: Path = Path("."), dry_run: bool = True,
                adopt: bool = False, allow_dirty: bool = False, update: bool = False) -> None:
    """Resolve a trusted local checkout; preview by default, --no-dry-run applies."""
    from agentops.catalog import distribute, resolve
    try:
        resolved = resolve(catalog, project, allow_dirty=allow_dirty, update=update)
        typer.echo(distribute(project, resolved, dry_run=dry_run, adopt=adopt))
        typer.echo(json.dumps({"config_revision": resolved["config_revision"],
                               "dry_run": dry_run}))
    except (ValueError, OSError) as error:
        raise typer.BadParameter(str(error)) from None


@config.command("status")
def configuration_status(project: Path = Path(".")) -> None:
    from agentops.catalog import config_status
    typer.echo(json.dumps(config_status(project)))


@catalog.command("fetch")
def catalog_fetch(
    release: Annotated[str, typer.Option("--release", help="Exact pinned tag, e.g. v0.1.0")],
    sha256: Annotated[str, typer.Option("--sha256", help="Trusted archive SHA-256 pin")],
    output: Annotated[Path, typer.Option("--output", help="New directory for package")],
    repository: Annotated[str, typer.Option("--repository")] = "altsun/agent-ops",
    base_url: Annotated[str, typer.Option("--base-url")] = "https://github.com",
    allow_loopback_http: Annotated[bool, typer.Option("--allow-loopback-http")] = False,
    timeout_seconds: Annotated[float, typer.Option("--timeout")] = 60.0,
) -> None:
    """Fetch and verify a pinned release package into a new local directory."""
    from agentops.catalog_release import FetchError, fetch_release

    try:
        result = fetch_release(
            release=release,
            sha256=sha256,
            output=output,
            repository=repository,
            base_url=base_url,
            allow_loopback_http=allow_loopback_http,
            timeout_seconds=timeout_seconds,
        )
    except FetchError as error:
        raise typer.BadParameter(str(error)) from None
    except OSError:
        raise typer.BadParameter("output_write_failed") from None
    typer.echo(json.dumps(result))


@config.command("rollback")
def config_rollback(revision: str, project: Path = Path("."), dry_run: bool = True) -> None:
    """Restore an owned snapshot, preserving manual text and rejecting drift."""
    from agentops.catalog import distribute, safe_path
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", revision):
        raise typer.BadParameter("invalid_revision")
    snapshot = safe_path(project.resolve(), f".agentops/snapshots/{revision[7:]}.json")
    resolved = json.loads(snapshot.read_text(encoding="utf-8"))
    if resolved.get("config_revision") != revision:
        raise typer.BadParameter("snapshot_revision_mismatch")
    typer.echo(distribute(project, resolved, dry_run=dry_run))


@app.command()
def setup(api_url: Annotated[str, typer.Option("--api-url")],
          environment: str = "production", allow_loopback_http: bool = False) -> None:
    """Initialize one installation. Does not install hooks/tasks or upload data."""
    root = data_root()
    path = root / "config.json"
    device = load_settings(root).device_id if path.exists() else str(uuid4())
    settings = Settings(device_id=device, api_url=api_url, environment=environment)  # type: ignore[arg-type]
    if (settings.environment == "production" and not api_url.startswith("https://")
            and not allow_loopback_http):
        raise typer.BadParameter("production requires HTTPS or explicit --allow-loopback-http")
    Outbox(root).initialize()
    save_settings(root, settings)
    typer.echo(json.dumps({"device_id": device, "hooks": "not_installed",
                           "scheduler": "not_installed"}))


@app.command()
def init(slug: str = "project", billing_mode: str = "unknown",
         profile: str | None = None, catalog_ref: str | None = None) -> None:
    """Register current project identity once; clone retains this UUID."""
    if billing_mode not in ("api_metered", "chatgpt_subscription", "unknown"):
        raise typer.BadParameter("invalid billing mode")
    path = Path.cwd() / ".agentops.yaml"
    manifest: dict[str, Any] = {
        "schema_version": 1, "project": {"id": str(uuid4()), "slug": slug},
        "telemetry": {"enabled": True, "billing_mode": billing_mode,
                      "billing_mode_source": "user_config"}}
    if profile is not None:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", profile):
            raise typer.BadParameter("invalid_profile")
        manifest["catalog"] = {"profile": profile}
        if catalog_ref is not None:
            manifest["catalog"]["ref"] = catalog_ref
    elif catalog_ref is not None:
        raise typer.BadParameter("catalog_ref_requires_profile")
    from agentops.contract import validator

    if not validator("project-manifest").is_valid(manifest):
        raise typer.BadParameter("Use a non-sensitive slug with label characters.")
    with path.open("x", encoding="utf-8") as stream:
        yaml.safe_dump(manifest, stream)


@app.command()
def status() -> None:
    typer.echo(json.dumps(Outbox(data_root()).status()))


@app.command("import-dsh")
def import_dsh(
        root: Annotated[Path | None, typer.Option(
            "--root", help="Explicit DSH sessions directory.")] = None,
        dry_run: Annotated[bool, typer.Option(
            "--dry-run", help="Read and validate without writing the outbox.")] = False,
        node: Annotated[str | None, typer.Option(
            "--node", help="Node executable for the local reader.")] = None,
) -> None:
    """Import DeepSeek Harness v4 session usage into the local outbox; never uploads."""
    from agentops.dsh_import import default_sessions_root, import_dsh_sessions

    data = data_root()
    try:
        settings = load_settings(data)
    except (OSError, ValueError):
        raise typer.BadParameter("setup_required") from None
    outbox = Outbox(data)
    if not dry_run and not outbox.path.exists():
        raise typer.BadParameter("setup_required")
    selected = root if root is not None else default_sessions_root()
    try:
        summary = import_dsh_sessions(outbox, settings.device_id, selected,
                                      dry_run=dry_run, node=node)
    except (OSError, ValueError) as error:
        raise typer.BadParameter(str(error)) from None
    typer.echo(json.dumps(summary, sort_keys=True))


@app.command("dsh-qr")
def dsh_qr_connect(
        host: Annotated[str | None, typer.Option(
            "--host", help=(
                "Concrete LAN IP the phone can reach; auto-detected by default."))] = None,
        port: Annotated[int, typer.Option(
            "--port", help="DSH web port (default 3080).")] = 3080,
        dsh: Annotated[Path | None, typer.Option(
            "--dsh", help="Path to dsh/dsh.cmd if auto-discovery fails.")] = None,
        show_link: Annotated[bool, typer.Option(
            "--show-link", help="Also print the one-use credential URL.")] = False,
        qr_style: Annotated[str, typer.Option(
            "--qr-style", help="QR rendering style: auto, ansi, or plain.")] = "auto",
) -> None:
    """Start DSH web, print a one-use phone login QR, and keep the host running."""
    from agentops.dsh_connect import DshConnectError, run_dsh_qr

    try:
        run_dsh_qr(host=host, port=port, dsh=dsh, show_link=show_link, qr_style=qr_style)
    except DshConnectError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None
    except KeyboardInterrupt:
        typer.echo("Stopped the DSH web host.")


@app.command()
def doctor() -> None:
    from agentops.scheduler import manage_task
    try:
        scheduler_state = manage_task("status", load_settings(data_root()).device_id,
                                      dry_run=False)["status"]
    except (ValueError, OSError, KeyError, subprocess.SubprocessError):
        scheduler_state = "unknown"
    typer.echo(json.dumps({**Outbox(data_root()).status(), "native_hooks": "unverified",
                           "native_token_mapping": "unverified", "trust": "unknown",
                           "scheduler": scheduler_state, "scope": "local_only"}))


@telemetry.command("sync")
def telemetry_sync(once: bool = True) -> None:
    """Upload queued events; invoked by a worker, never required for daily capture."""
    settings = load_settings(data_root())
    delivered = sync_once(Outbox(data_root()), settings, lambda: token(settings))
    typer.echo(json.dumps({"acked": delivered}))


@telemetry.command("queue")
def queue() -> None:
    status()


def report_data(metric: str, group_by: str, start: str | None, end: str | None,
                timezone: str, endpoint: str) -> dict[str, Any]:
    zone = ZoneInfo(timezone)
    now = datetime.now(zone)
    lower = datetime.fromisoformat(start) if start else now.replace(
        day=1, hour=0, minute=0, second=0, microsecond=0)
    if end:
        upper = datetime.fromisoformat(end)
    else:
        upper = now.replace(year=now.year + (now.month == 12),
                            month=1 if now.month == 12 else now.month+1,
                            day=1, hour=0, minute=0, second=0, microsecond=0)
    lower = lower.replace(tzinfo=zone) if lower.tzinfo is None else lower
    upper = upper.replace(tzinfo=zone) if upper.tzinfo is None else upper
    settings = load_settings(data_root())
    try:
        with httpx.Client(timeout=20, follow_redirects=False) as http:
            result = http.get(settings.api_url + endpoint,
                              params={"from": lower.astimezone(UTC).isoformat(),
                                      "to": upper.astimezone(UTC).isoformat(),
                                      "metric": metric.replace("-", "_"), "group_by": group_by,
                                      "timezone": timezone},
                              headers={"Authorization": f"Bearer {token(settings, 'report')}"})
            return report_json(result)
    except httpx.HTTPError:
        raise ReportUnavailable("report_transport_failure") from None


def render(data: dict[str, Any], format: str, group_by: str = "") -> None:
    if format == "table":
        project_names = {}
        if group_by == "project" and data["rows"]:
            from agentops.management import read_report

            rows = read_report("/v1/projects").get("rows")
            if not isinstance(rows, list) or any(
                not isinstance(row, dict) or not isinstance(row.get("id"), str)
                or not isinstance(row.get("slug"), str) for row in rows
            ):
                raise ReportUnavailable("report_invalid_response")
            project_names = {row["id"]: row["slug"] for row in rows}
        typer.echo(f"Khoảng thời gian: {data['from']} → {data['to']} (không gồm mốc cuối)")
        typer.echo(f"Múi giờ: {data['timezone']} | Chỉ gồm dữ liệu đã nhận trên server.")
        columns = [("group_key", "Nhóm"), ("usage_events", "Lượt gọi"),
                   ("usage_available_events", "Có usage"), ("input_tokens", "Token vào (k)"),
                   ("output_tokens", "Token ra (k)"),
                   ("cached_input_tokens", "Đọc cache (k)"),
                   ("cache_write_input_tokens", "Ghi cache (k)"),
                   ("cache_read_ratio", "Đọc cache (%)"),
                   ("cache_read_available_events", "Có số đọc"),
                   ("cache_write_available_events", "Có số ghi"),
                   ("cache_hit_events", "Lượt trúng cache")]
        if data["metric"] != "usage":
            typer.echo(f"Loại chi phí: {data['metric']}")
            columns += [("priced_events", "Có giá"), ("unpriced_events", "Chưa tính được"),
                        ("known_amount", "Tiền đã tính"), ("currency", "Tiền tệ")]
        if not data["rows"]:
            typer.echo("Không có dữ liệu trong khoảng thời gian này.")
            return
        if group_by == "project":
            columns.insert(0, ("project_name", "Project"))
        table_rows = [["Chưa biết" if row.get(key) is None else str(row[key])
                 for key, _ in columns] for row in data["rows"]]
        for source, row in zip(data["rows"], table_rows, strict=True):
            for i, (key, _) in enumerate(columns):
                if key == "project_name":
                    row[i] = project_names.get(source["group_key"], "Chưa biết")
                elif key in {"input_tokens", "output_tokens", "cached_input_tokens",
                             "cache_write_input_tokens"} and source.get(key) is not None:
                    row[i] = f"{Decimal(str(source[key])) / 1000:,.3f}"
                elif key == "cache_read_ratio" and source.get(key) is not None:
                    row[i] = f"{Decimal(str(source[key])) * 100:,.2f}"
        headers = [label for _, label in columns]
        widths = [max(cell_len(header), *(cell_len(row[i]) for row in table_rows))
                  for i, header in enumerate(headers)]
        for index, row in enumerate([headers, *table_rows]):
            cells = []
            for (key, _), value, width in zip(columns, row, widths, strict=True):
                padding = " " * (width - cell_len(value))
                cells.append(padding + value if index and key not in {
                    "group_key", "project_name", "currency"}
                             else value + padding)
            typer.echo(" | ".join(cells).rstrip())
        typer.echo("Có usage = lượt gọi có cả token vào và ra; token chỉ cộng phần đã biết.")
        typer.echo("Token hiển thị theo k: 1 k = 1.000 token.")
        typer.echo("Đọc cache (%) chỉ tính lượt có cả token vào và số đọc; "
                   "thiếu số liệu không được tính là 0. "
                   "Có số đọc/ghi là số lượt có số liệu tương ứng.")
        if data["metric"] != "usage":
            typer.echo("Tiền đã tính chỉ gồm phần có giá; thiếu usage/giá không được tính là 0.")
            typer.echo("api_equivalent là giá API quy đổi, không phải tiền subscription thực trả.")
    elif format == "json":
        typer.echo(json.dumps(data))
    elif format == "csv":
        stream = io.StringIO(newline="")
        rows = [{**{k: v for k, v in data.items() if k != "rows"}, **row}
                for row in data["rows"]]
        if rows:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        typer.echo(stream.getvalue(), nl=False)
    else:
        raise typer.BadParameter("format must be table, json or csv")


def display_central_report(metric: str, group_by: str, start: str | None, end: str | None,
                           timezone: str, endpoint: str, format: str) -> None:
    try:
        data = report_data(metric, group_by, start, end, timezone, endpoint)
        render(data, format, group_by)
    except ReportUnavailable as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from None


@app.command()
def cost(metric: str = "api-equivalent", group_by: str = "project",
         start: Annotated[str | None, typer.Option("--from")] = None,
         end: Annotated[str | None, typer.Option("--to")] = None,
         timezone: str = "Asia/Ho_Chi_Minh", format: str = "table",
         period: str = "month") -> None:
    if period != "month":
        raise typer.BadParameter("only month supported; use --from/--to for explicit range")
    display_central_report(metric, group_by, start, end, timezone, "/v1/costs", format)


@app.command()
def usage(group_by: str = "project",
          start: Annotated[str | None, typer.Option("--from")] = None,
          end: Annotated[str | None, typer.Option("--to")] = None,
          timezone: str = "Asia/Ho_Chi_Minh", format: str = "table") -> None:
    display_central_report("api-equivalent", group_by, start, end, timezone, "/v1/usage", format)


if __name__ == "__main__":
    app()
