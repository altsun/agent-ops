import csv
import io
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import typer
import yaml

from agentops.settings import Settings, data_root, load_settings, save_settings, token
from agentops.storage import Outbox
from agentops.transport import sync_once

app = typer.Typer(no_args_is_help=True, pretty_exceptions_show_locals=False)
telemetry = typer.Typer(no_args_is_help=True)
app.add_typer(telemetry, name="telemetry")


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
def init(slug: str = "project", billing_mode: str = "unknown") -> None:
    """Register current project identity once; clone retains this UUID."""
    if billing_mode not in ("api_metered", "chatgpt_subscription", "unknown"):
        raise typer.BadParameter("invalid billing mode")
    if not re.fullmatch(r"[A-Za-z0-9_.:/+@-]{1,128}", slug):
        raise typer.BadParameter("slug must be a bounded metadata identifier without spaces")
    path = Path.cwd() / ".agentops.yaml"
    with path.open("x", encoding="utf-8") as stream:
        yaml.safe_dump({"schema_version": 1, "project": {"id": str(uuid4()), "slug": slug},
                        "telemetry": {"enabled": True, "billing_mode": billing_mode,
                                      "billing_mode_source": "user_config"}}, stream)


@app.command()
def status() -> None:
    typer.echo(json.dumps(Outbox(data_root()).status()))


@app.command()
def doctor() -> None:
    typer.echo(json.dumps({**Outbox(data_root()).status(), "native_hooks": "unverified",
                           "native_token_mapping": "unverified", "trust": "unknown",
                           "scheduler": "not_installed", "scope": "local_only"}))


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
    with httpx.Client(timeout=20, follow_redirects=False) as http:
        result = http.get(settings.api_url + endpoint,
                          params={"from": lower.astimezone(UTC).isoformat(),
                                  "to": upper.astimezone(UTC).isoformat(),
                                  "metric": metric.replace("-", "_"), "group_by": group_by,
                                  "timezone": timezone},
                          headers={"Authorization": f"Bearer {token(settings, 'report')}"})
        result.raise_for_status()
        return dict(result.json())


def render(data: dict[str, Any], format: str) -> None:
    if format == "json":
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
        raise typer.BadParameter("format must be json or csv")


@app.command()
def cost(metric: str = "api-equivalent", group_by: str = "project",
         start: Annotated[str | None, typer.Option("--from")] = None,
         end: Annotated[str | None, typer.Option("--to")] = None,
         timezone: str = "Asia/Ho_Chi_Minh", format: str = "json",
         period: str = "month") -> None:
    if period != "month":
        raise typer.BadParameter("only month supported; use --from/--to for explicit range")
    render(report_data(metric, group_by, start, end, timezone, "/v1/costs"), format)


@app.command()
def usage(group_by: str = "project",
          start: Annotated[str | None, typer.Option("--from")] = None,
          end: Annotated[str | None, typer.Option("--to")] = None,
          timezone: str = "Asia/Ho_Chi_Minh", format: str = "json") -> None:
    render(report_data("api-equivalent", group_by, start, end, timezone, "/v1/usage"), format)


if __name__ == "__main__":
    app()
