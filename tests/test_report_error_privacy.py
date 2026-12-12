import httpx
import pytest
from typer.testing import CliRunner

from agentops import cli
from agentops.settings import Settings


@pytest.mark.parametrize("command", ["cost", "usage"])
@pytest.mark.parametrize(("mode", "code"), [
    ("redirect", "report_http_302"), ("service", "report_http_503"),
    ("invalid", "report_invalid_response"), ("transport", "report_transport_failure"),
])
def test_cli_reports_only_operator_safe_code(monkeypatch, event, command, mode, code):
    marker = "SYNTHETIC-DETAIL"
    settings = Settings(device_id=event["device_id"], api_url="https://reports.example.invalid")
    monkeypatch.setattr(cli, "load_settings", lambda _: settings)
    monkeypatch.setattr(cli, "token", lambda *_: "synthetic-report-token")
    requests = []

    def handler(request):
        requests.append(request)
        if mode == "transport":
            raise httpx.ConnectError(marker, request=request)
        if mode == "redirect":
            return httpx.Response(302, headers={"Location": f"/{marker}"}, text=marker)
        return httpx.Response(503 if mode == "service" else 200, text=marker)

    make_client = httpx.Client

    def fake_client(**options):
        assert options["follow_redirects"] is False
        return make_client(transport=httpx.MockTransport(handler), **options)

    monkeypatch.setattr(cli.httpx, "Client", fake_client)
    result = CliRunner().invoke(cli.app, [command])
    assert result.exit_code == 1 and len(requests) == 1
    assert result.stdout == "" and result.stderr == f"{code}\n"


@pytest.mark.parametrize("command", ["cost", "usage"])
@pytest.mark.parametrize(("mode", "code"), [
    ("redirect", "report_http_302"), ("service", "report_http_503"),
    ("malformed", "report_invalid_response"), ("bad_rows", "report_invalid_response"),
    ("transport", "report_transport_failure"),
])
def test_project_lookup_does_not_print_partial_output(monkeypatch, event, command, mode, code):
    from agentops import management

    settings = Settings(device_id=event["device_id"], api_url="https://reports.example.invalid")
    for module in (cli, management):
        monkeypatch.setattr(module, "load_settings", lambda _: settings)
        monkeypatch.setattr(module, "token", lambda *_: "synthetic-token")
    paths = []

    def handler(request):
        paths.append(request.url.path)
        if request.url.path != "/v1/projects":
            return httpx.Response(200, json={"rows": [{"group_key": "fixture"}]})
        if mode == "transport":
            raise httpx.ConnectError("Synthetic context", request=request)
        if mode == "bad_rows":
            return httpx.Response(200, json={"rows": [{"id": "fixture"}]})
        return httpx.Response({"redirect": 302, "service": 503, "malformed": 200}[mode],
                              text="Synthetic context")

    make_client = httpx.Client
    monkeypatch.setattr(cli.httpx, "Client", lambda **opts: make_client(
        transport=httpx.MockTransport(handler), **opts,
    ))
    result = CliRunner().invoke(cli.app, [command])
    assert result.exit_code == 1 and len(paths) == 2 and paths[1] == "/v1/projects"
    assert result.stdout == "" and result.stderr == f"{code}\n"
