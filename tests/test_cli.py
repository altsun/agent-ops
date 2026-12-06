import json

import httpx
import pytest
import yaml
from typer.testing import CliRunner

from agentops import cli
from agentops.settings import Settings

runner = CliRunner()


@pytest.mark.parametrize("command", ["usage", "cost"])
@pytest.mark.parametrize("format", ["table", "json", "csv"])
def test_report_formats_preserve_unknown_and_exact_amount(monkeypatch, command, format):
    data = {"from": "2026-11-01", "to": "2026-12-01", "timezone": "Asia/Ho_Chi_Minh",
            "metric": "usage" if command == "usage" else "api_equivalent",
            "rows": [{"group_key": "synthetic-project", "usage_events": "2",
                      "usage_available_events": "1", "input_tokens": "1234",
                      "output_tokens": None, "priced_events": "1", "unpriced_events": "1",
                      "known_amount": "0.1234567890123456789", "currency": "USD"}]}
    monkeypatch.setattr(cli, "report_data", lambda *args: data)
    def projects(path):
        assert format == "table" and path == "/v1/projects"
        return {"rows": [{"id": "synthetic-project", "slug": "demo-project"}]}
    monkeypatch.setattr("agentops.management.read_report", projects)
    args = [command] if format == "table" else [command, "--format", format]
    result = runner.invoke(cli.app, args)
    assert result.exit_code == 0, result.output
    if format == "json":
        assert json.loads(result.stdout) == data
    elif format == "csv":
        import csv
        import io
        row = next(csv.DictReader(io.StringIO(result.stdout)))
        assert row["known_amount"] == "0.1234567890123456789"
        assert row["output_tokens"] == ""
    else:
        assert "Chưa biết" in result.stdout and "Token vào" in result.stdout
        assert "demo-project" in result.stdout and "synthetic-project" in result.stdout
        assert "1.234" in result.stdout and "Token vào (k)" in result.stdout
        assert "đã nhận trên server" in result.stdout
        if command == "cost":
            assert "0.1234567890123456789" in result.stdout
            assert "không phải tiền subscription" in result.stdout
        else:
            assert "Tiền đã tính" not in result.stdout


def test_empty_report_explains_no_data(monkeypatch):
    monkeypatch.setattr(cli, "report_data", lambda *args: {
        "from": "2026-11-01", "to": "2026-12-01", "timezone": "UTC",
        "metric": "usage", "rows": [],
    })
    result = runner.invoke(cli.app, ["usage", "--group-by", "model"])
    assert result.exit_code == 0, result.output
    assert "Không có dữ liệu" in result.stdout


def test_table_aligns_unicode_columns_and_numbers(monkeypatch):
    from rich.cells import cell_len

    monkeypatch.setattr(cli, "report_data", lambda *args: {
        "from": "2026-11-01", "to": "2026-12-01", "timezone": "UTC", "metric": "usage",
        "rows": [{"group_key": group, "usage_events": count, "usage_available_events": count,
                  "input_tokens": "1307406", "output_tokens": "5538"}
                 for group, count in [("synthetic-e\u0301", "2"), ("synthetic-项目", "25")]],
    })
    result = runner.invoke(cli.app, ["usage", "--group-by", "model"])
    assert result.exit_code == 0, result.output
    lines = [line for line in result.stdout.splitlines()
             if line.startswith(("Nhóm", "synthetic-"))]
    positions = [[cell_len(line[:i]) for i, char in enumerate(line) if char == "|"]
                 for line in lines]
    assert len(lines) == 3 and positions[0] == positions[1] == positions[2]
    assert lines[1].split("|")[1].endswith(" 2 ")
    assert "1,307.406" in result.stdout and "5.538" in result.stdout
    assert all(not line.endswith(" ") for line in lines)


def test_project_dotenv_cannot_change_report_configuration(tmp_path, monkeypatch, event):
    import sys
    from types import SimpleNamespace

    from agentops import management

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED", raising=False)
    (tmp_path / ".env").write_text(
        'AGENTOPS_REPORT_TOKEN=synthetic-untrusted\n'
        'AGENTOPS_DATA_DIR=unexpected\n'
        'HTTPS_PROXY=http://proxy.invalid\n', encoding="utf-8",
    )
    root = tmp_path / "trusted"
    monkeypatch.delenv("AGENTOPS_DATA_DIR")
    monkeypatch.setattr("agentops.paths.user_data_path", lambda *args, **kwargs: root)
    cli.save_settings(root, Settings(
        device_id=event["device_id"], api_url="https://reports.invalid",
    ))
    monkeypatch.setitem(sys.modules, "keyring", SimpleNamespace(
        get_password=lambda *args: "synthetic-keyring",
    ))

    def request(req):
        assert str(req.url) == "https://reports.invalid/v1/quality"
        assert req.headers["Authorization"] == "Bearer synthetic-keyring"
        return httpx.Response(200, json={"rows": []})

    cli.Outbox(root).initialize()
    client = httpx.Client(transport=httpx.MockTransport(request))
    monkeypatch.setattr(management.httpx, "Client", lambda **kwargs: client)
    result = runner.invoke(cli.app, ["quality"])
    assert result.exit_code == 0, result.exception


def test_init_rejects_path_as_project_slug(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(cli.app, ["init", "--slug", "/home/synthetic/private"])
    assert result.exit_code != 0
    assert not (tmp_path / ".agentops.yaml").exists()


def test_production_loopback_requires_explicit_opt_in(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTOPS_DATA_DIR", str(tmp_path / "isolated"))
    args = ["setup", "--api-url", "http://127.0.0.1:8787"]
    assert runner.invoke(cli.app, args).exit_code != 0
    assert runner.invoke(cli.app, [*args, "--allow-loopback-http"]).exit_code == 0
    assert runner.invoke(cli.app, ["setup", "--api-url", "http://public.example",
                                   "--allow-loopback-http"]).exit_code != 0


def test_setup_retains_device_and_installs_nothing(tmp_path, monkeypatch):
    root = tmp_path / "data"
    monkeypatch.setenv("AGENTOPS_DATA_DIR", str(root))
    args = ["setup", "--api-url", "http://localhost:8787", "--environment", "test"]
    first = runner.invoke(cli.app, args)
    second = runner.invoke(cli.app, args)
    assert first.exit_code == second.exit_code == 0
    assert json.loads(first.stdout)["device_id"] == json.loads(second.stdout)["device_id"]
    assert json.loads(first.stdout)["hooks"] == "not_installed"
    assert json.loads(first.stdout)["scheduler"] == "not_installed"
    # Empty worker neither accesses credentials nor networks.
    empty = runner.invoke(cli.app, ["telemetry", "sync", "--once"])
    assert empty.exit_code == 0 and json.loads(empty.stdout) == {"acked": 0}


def test_project_identity_stable_and_existing_manifest_preserved(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    first = runner.invoke(cli.app, ["init", "--slug", "demo"])
    assert first.exit_code == 0
    path = tmp_path / ".agentops.yaml"
    before = path.read_bytes()
    assert yaml.safe_load(before)["project"]["id"]
    assert runner.invoke(cli.app, ["init", "--slug", "other"]).exit_code != 0
    assert path.read_bytes() == before


@pytest.mark.parametrize("url", ["http://public.example", "https://secret@host.example",
                                 "https://host.example?token=secret"])
def test_endpoint_restrictions(url, event):
    with pytest.raises(ValueError):
        Settings(device_id=event["device_id"], api_url=url)


def test_local_month_dates_convert_to_half_open_utc_range(monkeypatch, event):
    settings = Settings(device_id=event["device_id"], api_url="http://localhost:8787")
    monkeypatch.setattr(cli, "load_settings", lambda _: settings)
    monkeypatch.setattr(cli, "token", lambda *_: "synthetic-report-token")
    def handler(request):
        assert request.url.params["from"] == "2026-10-31T17:00:00+00:00"
        assert request.url.params["to"] == "2026-11-30T17:00:00+00:00"
        assert request.url.params["metric"] == "api_equivalent"
        return httpx.Response(200, json={"rows": []})
    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(cli.httpx, "Client", lambda **_: client)
    assert cli.report_data("api-equivalent", "project", "2026-11-01", "2026-12-01",
                           "Asia/Ho_Chi_Minh", "/v1/costs") == {"rows": []}


@pytest.mark.parametrize("metric", ["usage", "api_equivalent"])
def test_cache_report_formats_known_and_unknown_counters(capsys, metric):
    data = {"from": "2026-11-01", "to": "2026-12-01", "timezone": "UTC",
            "metric": metric, "rows": [
                {"group_key": "synthetic-model", "cached_input_tokens": "8000",
                 "cache_write_input_tokens": "3000", "cache_read_ratio": "0.6666666667",
                 "cache_read_available_events": "1", "cache_write_available_events": "1",
                 "cache_hit_events": "1"},
                {"group_key": "synthetic-unknown", "cached_input_tokens": None,
                 "cache_write_input_tokens": None, "cache_read_ratio": None}]}
    cli.render(data, "table", "model")
    output = capsys.readouterr().out
    assert "Đọc cache (k)" in output and "Ghi cache (k)" in output
    assert "8.000" in output and "3.000" in output and "66.67" in output
    assert "Chưa biết" in output
    cli.render(data, "json", "model")
    assert json.loads(capsys.readouterr().out)["rows"] == data["rows"]


@pytest.mark.parametrize("state", ["Ready", "Running", "not_installed", "unknown"])
def test_doctor_checks_scheduler_without_installing(tmp_path, monkeypatch, event, state):
    from agentops.settings import save_settings
    from agentops.storage import Outbox
    root = tmp_path / "data"
    monkeypatch.setenv("AGENTOPS_DATA_DIR", str(root))
    Outbox(root).initialize()
    save_settings(root, Settings(device_id=event["device_id"], api_url="https://example.invalid"))
    def status(action, device, *, dry_run):
        assert action == "status" and device == event["device_id"] and dry_run is False
        if state == "unknown":
            raise ValueError("scheduler_operation_failed")
        return {"status": state}
    monkeypatch.setattr("agentops.scheduler.manage_task", status)
    result = runner.invoke(cli.app, ["doctor"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["scheduler"] == state


def test_review_report_uses_only_requested_file(tmp_path, monkeypatch):
    sample = tmp_path / "review.jsonl"
    sample.write_text(json.dumps({
        "sample_id": "R1",
        "workflow": "codex",
        "change_kind": "fix",
        "size": "small",
        "review_state": "complete",
        "active_review_seconds": 180,
        "rework_required": True,
    }) + "\n", encoding="utf-8")

    def disallow(*args, **kwargs):
        pytest.fail("review-report must not resolve settings, credentials or HTTP clients")

    monkeypatch.setattr(cli, "load_settings", disallow)
    monkeypatch.setattr(cli, "token", disallow)
    monkeypatch.setattr(httpx, "Client", disallow)
    result = runner.invoke(cli.app, ["review-report", str(sample)])
    assert result.exit_code == 0, result.output
    cohort, = json.loads(result.stdout)["cohorts"]
    assert cohort["median_active_review_seconds"] == 180
    assert cohort["rework_rate_bps"] == 10000
    assert "sample_id" not in result.stdout


@pytest.mark.parametrize("live", [False, True])
def test_dashboard_cli_makes_only_explicit_report_reads(monkeypatch, live):
    from agentops import dashboard

    calls = []
    demo = dashboard.demo_data("model")

    def fake_report(metric, group, start, end, timezone, endpoint):
        calls.append((metric, group, endpoint))
        return demo.usage if endpoint == "/v1/usage" else demo.costs

    class FakeServer:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def serve_forever(self):
            return None

    def fake_server(loader, port):
        assert port == 0
        data = loader("model")
        assert data.synthetic is not live
        assert data.review is None or not live
        return FakeServer(), "http://127.0.0.1:1234/private/"

    monkeypatch.setattr(cli, "report_data", fake_report)
    monkeypatch.setattr(dashboard, "create_dashboard_server", fake_server)
    args = ["dashboard", "--live"] if live else ["dashboard"]
    result = runner.invoke(cli.app, args)
    assert result.exit_code == 0, result.output
    assert "Open privately on this computer" in result.stdout
    assert calls == (
        [("api-equivalent", "model", "/v1/usage"), ("api-equivalent", "model", "/v1/costs")]
        if live else []
    )
