import hashlib
import io
import json
import re
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import yaml
from typer.testing import CliRunner

from agentops import cli, dsh_connect
from agentops.dsh_connect import (
    DshConnectError,
    DshWebHost,
    LaunchCommand,
    QrTicket,
    WorkspaceMirrorResult,
    _create_ticket,
    _deployment_interval,
    _desktop_launch,
    _offer_phone_login,
    _open_owner_client,
    _rpc,
    _ticket_state,
    build_launch,
    find_dsh,
    mirror_desktop_workspaces,
    phone_state_root,
    prepare_phone_overlay,
    render_qr_terminal,
    validate_connect_host,
)
from agentops.qr import QrEncodeError, encode_qr

runner = CliRunner()
BASE = "http://192.168.1.20:3080/"
TICKET_URL_1 = BASE + "?login=qr#" + "a" * 43
TICKET_URL_2 = BASE + "?login=qr#" + "b" * 43


def _answer(request: httpx.Request, value: Any) -> httpx.Response:
    body = json.loads(request.content)
    return httpx.Response(200, json={
        "type": "server-response",
        "rpcId": body["rpcId"],
        "result": {"ok": True, "value": value},
    })


def _status(state: str | None, *, availability: str = "available",
            poll_ms: int = 1000) -> dict[str, Any]:
    return {"url": BASE.rstrip("/"), "availability": availability, "loginUrlAllowed": True,
            "ticket": state or "none", "pollIntervalMs": poll_ms}


def _workspace_record(path: str, title: str, session_ids: list[str]) -> dict[str, Any]:
    return {
        "path": path, "title": title, "sessionIds": session_ids,
        "createdAt": "2026-12-20T00:00:00.000Z", "updatedAt": "2026-12-20T00:00:00.000Z",
    }


def _workspace_store(
    workspaces: dict[str, dict[str, Any]],
    *,
    order: list[str] | None = None,
    default: str | None = None,
    archived: list[str] | None = None,
    pinned: list[str] | None = None,
    pending: dict[str, str] | None = None,
) -> dict[str, Any]:
    state: dict[str, Any] = {
        "initialized": True,
        "workspaceIds": list(workspaces) if order is None else order,
        "archivedSessionIds": list(archived or []),
        "pinnedSessionIds": list(pinned or []),
    }
    if default is not None:
        state["defaultWorkspaceId"] = default
    if pending is not None:
        state["pendingMutation"] = pending
    return {
        "unit": {"name": "workspace", "version": 2},
        "global": state,
        "tables": {"workspaces": workspaces},
    }


# Golden matrices were checked with zxing-cpp 3.2.2 as an independent decoder.
@pytest.mark.parametrize(("payload", "version", "mask", "digest"), [
    ("https://example.com/", 2, 6,
     "00ae46a47f1fbd93a97ffe838a1484821f53cd19ea3e6ea0e54eb799e3f5a3d4"),
    ("http://192.168.1.12:3080/?login=qr#" + "A" * 43, 5, 4,
     "5a55ff2dbff54cb6fd34ff87c265607979fe7436dc7f8c29d2704026397d051c"),
    ("x" * 200, 10, 0, "750d745db4aee09b5c9b697460b281158c0082a31e53c4f09d5f822ae023e10f"),
])
def test_qr_known_answer_vectors(payload, version, mask, digest):
    code = encode_qr(payload)
    flat = "".join("1" if cell else "0" for row in code.modules for cell in row)
    assert (code.version, code.mask, code.size) == (version, mask, 4 * version + 17)
    assert hashlib.sha256(flat.encode("ascii")).hexdigest() == digest


def test_qr_capacity_boundaries_and_arguments():
    assert encode_qr(b"x" * 14).version == 1
    assert encode_qr(b"x" * 15).version == 2
    largest = encode_qr(b"x" * 2331)
    assert largest.version == 40 and largest.size == 177
    with pytest.raises(QrEncodeError):
        encode_qr(b"x" * 2332)
    with pytest.raises(QrEncodeError):
        encode_qr("x", error_correction="Z")
    with pytest.raises(QrEncodeError):
        encode_qr("x", mask=8)


def test_qr_plain_rendering_has_four_module_quiet_zone():
    code = encode_qr("https://example.com/")
    rendered = render_qr_terminal(code, style="plain").splitlines()
    total = code.size + 8
    assert len(rendered) == total
    assert rendered[:4] == ["  " * total] * 4
    assert rendered[-4:] == ["  " * total] * 4
    for y, row in enumerate(code.modules):
        line = rendered[4 + y]
        assert len(line) == total * 2
        for x, dark in enumerate(row):
            assert (line[2 * (4 + x):2 * (4 + x) + 2] == "##") is dark


def test_qr_ansi_rendering_uses_explicit_colours_and_half_blocks():
    code = encode_qr("https://example.com/")
    rendered = render_qr_terminal(code, style="ansi").splitlines()
    assert len(rendered) == (code.size + 8 + 1) // 2
    assert rendered[0].startswith("\x1b[38;2;255;255;255;48;2;255;255;255m")
    assert rendered[0].endswith("\x1b[0m")
    assert all(
        len(re.sub(r"\x1b\[[0-9;]*m", "", line)) == code.size + 8
        for line in rendered
    )


def test_qr_style_rejects_unknown_value(monkeypatch):
    with pytest.raises(DshConnectError, match="qr-style"):
        render_qr_terminal(encode_qr("x"), style="bogus")


@pytest.mark.parametrize("host", ["127.0.0.1", "127.1.2.3", "::1", "0.0.0.0", "224.0.0.1"])
def test_connect_host_rejects_unreachable_or_wildcard_addresses(host):
    with pytest.raises(DshConnectError):
        validate_connect_host(host)


@pytest.mark.parametrize("host", ["192.168.1.20", "10.0.0.5", "fd00::20"])
def test_connect_host_accepts_concrete_non_loopback_ip(host):
    assert validate_connect_host(host) == host


def test_connect_host_rejects_hostname():
    with pytest.raises(DshConnectError, match="IP"):
        validate_connect_host("my-pc.local")


def test_desktop_launcher_bypasses_cmd_wrapper(tmp_path, monkeypatch):
    app = tmp_path / "DeepSeek Harness"
    exe = app / "DeepSeek Harness.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"synthetic")
    archive = app / "resources" / "app.asar"
    archive.parent.mkdir(parents=True)
    archive.write_bytes(b"synthetic")
    cmd = app / "resources" / "runtime" / "cli" / "bin" / "dsh.cmd"
    cmd.parent.mkdir(parents=True)
    cmd.write_text("@echo off\n", encoding="ascii")
    args = ["--profile", "web", "--host", "192.168.1.20", "--port", "3080", "--no-open"]
    launch = _desktop_launch(cmd, args)
    assert launch is not None
    assert Path(launch.argv[0]) == exe
    assert launch.argv[1] == "--expose-internals"
    assert Path(launch.argv[2]) == (
        app / "resources" / "app.asar" / "dsh" / "node_modules" / "@deepseek-ai"
        / "dsh-desktop-host" / "lib" / "cli.js"
    )
    assert launch.argv[3:] == tuple(args)
    assert launch.env_overrides == (("ELECTRON_RUN_AS_NODE", "1"),)
    assert launch.tree_kill is False
    monkeypatch.setattr(dsh_connect, "os", SimpleNamespace(name="nt", environ={}))
    assert build_launch(cmd, "192.168.1.20", 3080) == launch


@pytest.mark.parametrize("suffix", [".cmd", ".bat"])
def test_build_launch_rejects_unfamiliar_windows_shell_wrapper(tmp_path, monkeypatch, suffix):
    wrapper = tmp_path / "generic" / "resources" / "runtime" / "cli" / "bin" / f"dsh{suffix}"
    wrapper.parent.mkdir(parents=True)
    wrapper.write_text("synthetic", encoding="ascii")
    monkeypatch.setattr(
        dsh_connect, "os", SimpleNamespace(name="nt", environ={"COMSPEC": "synthetic-cmd.exe"})
    )
    with pytest.raises(DshConnectError, match="Unsupported DSH shell wrapper"):
        build_launch(wrapper, "192.168.1.20", 3080)


def test_build_launch_uses_concrete_host_and_no_open(tmp_path):
    executable = tmp_path / "synthetic-dsh"
    executable.write_text("", encoding="ascii")
    launch = build_launch(executable, "192.168.1.20", 3123)
    assert launch.argv == (
        str(executable), "--profile", "web", "--host", "192.168.1.20",
        "--port", "3123", "--no-open",
    )


def test_build_launch_passes_phone_overlay_before_web_app_args(tmp_path):
    executable = tmp_path / "synthetic-dsh"
    executable.write_text("", encoding="ascii")
    overlay = tmp_path / "state with spaces" / "cordis.patch.yml"
    launch = build_launch(executable, "192.168.1.20", 3123, patch=overlay)
    assert launch.argv == (
        str(executable), "--profile", "web", "--patch", str(overlay.resolve()),
        "--host", "192.168.1.20", "--port", "3123", "--no-open",
    )


def test_phone_overlay_isolates_sessions_and_workspaces(tmp_path, monkeypatch):
    home = tmp_path / "dsh home's dir"
    monkeypatch.setenv("DSH_HOME", str(home))

    assert phone_state_root() == home / "agentops-phone"
    overlay = prepare_phone_overlay()
    state = phone_state_root()

    assert overlay == state / "cordis.patch.yml"
    rows = yaml.safe_load(overlay.read_text(encoding="utf-8"))
    assert rows == [
        {"id": "session-persistence-jsonl", "config": {"root": str(state / "sessions")}},
        {"id": "storage-json", "config": {"root": str(state / "storages")}},
    ]
    assert (state / "sessions").is_dir()
    assert (state / "storages").is_dir()
    # The shared DSH roots stay untouched; only the two mutable roots move.
    assert not (home / "sessions").exists()
    assert not (home / "storages").exists()


def test_phone_overlay_defaults_to_user_dsh_home(tmp_path, monkeypatch):
    monkeypatch.delenv("DSH_HOME", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert phone_state_root() == tmp_path / ".dsh" / "agentops-phone"


def test_mirror_desktop_workspaces_seeds_empty_phone_store(tmp_path, monkeypatch):
    home = tmp_path / "dsh"
    monkeypatch.setenv("DSH_HOME", str(home))
    desktop_path = home / "storages" / "workspace.json"
    desktop_path.parent.mkdir(parents=True)
    desktop = _workspace_store({
        "desk-alpha": _workspace_record(r"C:\Work\alpha", "Alpha", ["session-desk-alpha"]),
        "desk-beta": _workspace_record(r"C:\Work\beta", "Beta", ["session-desk-beta"]),
    }, default="desk-beta", archived=["session-desk-alpha"], pinned=["session-desk-beta"])
    desktop_path.write_text(json.dumps(desktop), encoding="utf-8")
    before = desktop_path.read_bytes()

    overlay = prepare_phone_overlay()
    result = mirror_desktop_workspaces()

    assert result == WorkspaceMirrorResult(total=2, added=2, problem=None)
    phone_path = overlay.parent / "storages" / "workspace.json"
    phone = json.loads(phone_path.read_text(encoding="utf-8"))
    assert phone["unit"] == {"name": "workspace", "version": 2}
    assert phone["global"]["initialized"] is True
    assert phone["global"]["workspaceIds"] == ["desk-alpha", "desk-beta"]
    assert phone["global"]["defaultWorkspaceId"] == "desk-beta"
    assert phone["global"]["archivedSessionIds"] == []
    assert phone["global"]["pinnedSessionIds"] == []
    for workspace_id in ("desk-alpha", "desk-beta"):
        record = phone["tables"]["workspaces"][workspace_id]
        original = desktop["tables"]["workspaces"][workspace_id]
        assert record["path"] == original["path"]
        assert record["title"] == original["title"]
        assert record["createdAt"] == original["createdAt"]
        assert record["updatedAt"] == original["updatedAt"]
        assert record["sessionIds"] == []
    phone_text = phone_path.read_text(encoding="utf-8")
    assert "session-desk-alpha" not in phone_text
    assert "session-desk-beta" not in phone_text
    assert desktop_path.read_bytes() == before


def test_mirror_desktop_workspaces_merges_and_preserves_phone_sessions(tmp_path, monkeypatch):
    home = tmp_path / "dsh"
    monkeypatch.setenv("DSH_HOME", str(home))
    desktop_path = home / "storages" / "workspace.json"
    desktop_path.parent.mkdir(parents=True)
    desktop_path.write_text(json.dumps(_workspace_store({
        "desk-alpha": _workspace_record(r"C:\Work\alpha", "Alpha Desktop", ["session-desk-alpha"]),
        "desk-default": _workspace_record(
            r"C:\Work\default", "Default Desktop", ["session-desk-default"]),
        "desk-beta": _workspace_record(r"C:\Work\beta", "Beta Desktop", ["session-desk-beta"]),
    }, default="desk-default")), encoding="utf-8")
    overlay = prepare_phone_overlay()
    phone_path = overlay.parent / "storages" / "workspace.json"
    phone = _workspace_store({
        "phone-default": {
            "path": r"C:\Work\default", "title": "My phone name",
            "sessionIds": ["session-phone-default"],
            "createdAt": "2026-12-21T00:00:00.000Z", "updatedAt": "2026-12-21T01:00:00.000Z",
        },
        "phone-extra": {
            "path": r"C:\Work\phone-only", "title": "Phone only",
            "sessionIds": ["session-phone-extra"],
            "createdAt": "2026-12-21T02:00:00.000Z", "updatedAt": "2026-12-21T03:00:00.000Z",
        },
    }, order=["phone-extra", "phone-default"], default="phone-default",
        archived=["session-phone-extra"], pinned=["session-phone-default"])
    phone_path.write_text(json.dumps(phone), encoding="utf-8")

    result = mirror_desktop_workspaces()

    assert result == WorkspaceMirrorResult(total=3, added=2, problem=None)
    merged = json.loads(phone_path.read_text(encoding="utf-8"))
    assert merged["global"]["workspaceIds"] == [
        "desk-alpha", "phone-default", "desk-beta", "phone-extra",
    ]
    assert merged["global"]["defaultWorkspaceId"] == "phone-default"
    assert merged["global"]["archivedSessionIds"] == ["session-phone-extra"]
    assert merged["global"]["pinnedSessionIds"] == ["session-phone-default"]
    records = merged["tables"]["workspaces"]
    assert records["phone-default"] == {
        "path": r"C:\Work\default", "title": "Default Desktop",
        "sessionIds": ["session-phone-default"],
        "createdAt": "2026-12-21T00:00:00.000Z", "updatedAt": "2026-12-21T01:00:00.000Z",
    }
    assert records["phone-extra"] == phone["tables"]["workspaces"]["phone-extra"]
    assert records["desk-alpha"]["sessionIds"] == []
    assert records["desk-beta"]["sessionIds"] == []
    assert "session-desk-alpha" not in json.dumps(merged)
    assert "session-desk-default" not in json.dumps(merged)
    assert "session-desk-beta" not in json.dumps(merged)

    first = phone_path.read_bytes()
    again = mirror_desktop_workspaces()
    assert again == WorkspaceMirrorResult(total=3, added=0, problem=None)
    assert phone_path.read_bytes() == first


@pytest.mark.parametrize(("desktop_text", "phone_text"), [
    ("not json", json.dumps(_workspace_store({}))),
    (json.dumps(_workspace_store(
        {"desk-alpha": _workspace_record(r"C:\Work\alpha", "Alpha", [])},
        pending={"operation": "delete", "workspaceId": "desk-alpha"},
    )), json.dumps(_workspace_store({}))),
    (json.dumps(_workspace_store(
        {"desk-alpha": _workspace_record(r"C:\Work\alpha", "Alpha", [])},
    )), "not json"),
])
def test_mirror_desktop_workspaces_skips_unusable_stores(
    tmp_path, monkeypatch, desktop_text, phone_text,
):
    home = tmp_path / "dsh"
    monkeypatch.setenv("DSH_HOME", str(home))
    desktop_path = home / "storages" / "workspace.json"
    desktop_path.parent.mkdir(parents=True)
    desktop_path.write_text(desktop_text, encoding="utf-8")
    overlay = prepare_phone_overlay()
    phone_path = overlay.parent / "storages" / "workspace.json"
    phone_path.write_text(phone_text, encoding="utf-8")
    before = phone_path.read_bytes()

    result = mirror_desktop_workspaces()

    assert result.problem is not None
    assert result.total == 0 and result.added == 0
    assert phone_path.read_bytes() == before


def test_find_dsh_explicit_path_and_windows_install_fallback(tmp_path, monkeypatch):
    explicit = tmp_path / "my-dsh"
    explicit.write_text("", encoding="ascii")
    assert find_dsh(explicit) == explicit.resolve()
    with pytest.raises(DshConnectError):
        find_dsh(tmp_path / "missing")

    monkeypatch.setattr(dsh_connect.shutil, "which", lambda _name: None)
    local = tmp_path / "Local"
    candidate = (local / "Programs" / "DeepSeek Harness" / "resources" / "runtime"
                 / "cli" / "bin" / "dsh.cmd")
    candidate.parent.mkdir(parents=True)
    candidate.write_text("@echo off\n", encoding="ascii")
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    assert find_dsh() == candidate

    candidate.unlink()
    with pytest.raises(DshConnectError):
        find_dsh()


def test_rpc_posts_envelope_and_reads_value():
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["path"] = request.url.path
        seen["origin"] = request.headers.get("origin")
        body = json.loads(request.content)
        seen["body"] = body
        return _answer(request, _status(None))

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        interval = _deployment_interval(client, BASE)
    assert interval == 1.0
    assert seen["method"] == "POST" and seen["path"] == "/api/remoteConnection/status"
    assert seen["origin"] == "http://192.168.1.20:3080"
    assert seen["body"]["type"] == "client-request"
    assert seen["body"]["method"] == "remoteConnection/status"
    assert seen["body"]["payload"] == {"args": {"id": None}}
    assert "rpcId" in seen["body"]


def test_deployment_reasons_and_interval_clamp():
    for availability, phrase in [("untrusted-host", "not trusted"),
                                 ("unreachable-host", "not reachable")]:
        def handler(request: httpx.Request, availability: str = availability) -> httpx.Response:
            return _answer(request, _status(None, availability=availability))

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(DshConnectError, match=phrase):
                _deployment_interval(client, BASE)

    def slow_handler(request: httpx.Request) -> httpx.Response:
        return _answer(request, _status(None, poll_ms=99_999))

    with httpx.Client(transport=httpx.MockTransport(slow_handler)) as client:
        assert _deployment_interval(client, BASE) == 5.0


def test_create_ticket_and_state_validation():
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if body["method"] == "remoteConnection/create":
            assert body["payload"] == {"args": {}}
            return _answer(request, {"id": "t1", "url": TICKET_URL_1, "lifetimeMs": 120000})
        assert body["payload"] == {"args": {"id": "t1"}}
        return _answer(request, _status("pending"))

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        ticket = _create_ticket(client, BASE)
        assert ticket == QrTicket(id="t1", url=TICKET_URL_1, lifetime_ms=120000)
        assert _ticket_state(client, BASE, "t1") == "pending"

    def broken(request: httpx.Request) -> httpx.Response:
        return _answer(request, {"id": "t1", "url": TICKET_URL_1})

    with httpx.Client(transport=httpx.MockTransport(broken)) as client:
        with pytest.raises(DshConnectError, match="invitation"):
            _create_ticket(client, BASE)


def test_rpc_error_envelope_and_http_status_never_include_ticket_url():
    def refused(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        return httpx.Response(200, json={
            "type": "server-response", "rpcId": body["rpcId"],
            "result": {"ok": False, "error": {
                "code": "remote-connection/unavailable", "message": "synthetic failure",
                "details": {"url": TICKET_URL_1},
            }},
        })

    with httpx.Client(transport=httpx.MockTransport(refused)) as client:
        with pytest.raises(DshConnectError) as error:
            _rpc(client, BASE, "remoteConnection/create", {})
    assert "remote-connection/unavailable" in str(error.value)
    assert TICKET_URL_1 not in str(error.value)

    def broken_status(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="nope")

    with httpx.Client(transport=httpx.MockTransport(broken_status)) as client:
        with pytest.raises(DshConnectError, match="HTTP 503"):
            _rpc(client, BASE, "remoteConnection/create", {})


def test_owner_login_follows_redirect_and_keeps_cookie(monkeypatch):
    real_client = httpx.Client
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, request.url.query.decode()))
        if request.url.params.get("token") == "synthetic-launch":
            return httpx.Response(303, headers={
                "Location": "/", "Set-Cookie": "dsh-auth-synthetic=ok; Path=/",
            })
        return httpx.Response(200, text="application")

    def factory(*args: Any, **kwargs: Any) -> httpx.Client:
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(dsh_connect.httpx, "Client", factory)
    with _open_owner_client(BASE + "?token=synthetic-launch") as client:
        assert client.cookies.get("dsh-auth-synthetic") == "ok"
        assert client.get(BASE).status_code == 200
    assert seen[0] == ("/", "token=synthetic-launch")


def test_owner_login_failure_does_not_echo_token(monkeypatch):
    real_client = httpx.Client

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params.get("token") == "synthetic-launch"
        return httpx.Response(401, text="no")

    def factory(*args: Any, **kwargs: Any) -> httpx.Client:
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(dsh_connect.httpx, "Client", factory)
    with pytest.raises(DshConnectError) as error:
        with _open_owner_client(BASE + "?token=synthetic-launch"):
            pass
    assert "HTTP 401" in str(error.value)
    assert "synthetic-launch" not in str(error.value)


def test_offer_phone_login_polls_pending_then_reports_used():
    states = {"t1": ["pending", "used"]}
    creates: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        args = body["payload"]["args"]
        if body["method"] == "remoteConnection/create":
            creates.append("t1")
            return _answer(request, {"id": "t1", "url": TICKET_URL_1, "lifetimeMs": 120000})
        if args["id"] is None:
            return _answer(request, _status(None))
        return _answer(request, _status(states["t1"].pop(0)))

    emits: list[str] = []
    slept: list[float] = []
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        _offer_phone_login(client, BASE, emit=emits.append, sleep=slept.append,
                           qr_style="plain", show_link=False, server_running=lambda: True)

    assert creates == ["t1"]
    assert slept == [1.0]
    assert emits[0].startswith("Scan this QR code")
    renders = [line for line in emits if "##" in line]
    assert len(renders) == 1
    assert TICKET_URL_1 not in "\n".join(emits)
    assert "[ok] Phone signed in. Keep this window open to use DSH." in emits
    assert any("expires in 120 seconds" in line for line in emits)


def test_offer_phone_login_replaces_expired_ticket():
    create_count = 0
    t1_states = ["expired"]
    t2_states = ["used"]

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal create_count
        body = json.loads(request.content)
        args = body["payload"]["args"]
        if body["method"] == "remoteConnection/create":
            create_count += 1
            if create_count == 1:
                return _answer(request, {"id": "t1", "url": TICKET_URL_1, "lifetimeMs": 120000})
            return _answer(request, {"id": "t2", "url": TICKET_URL_2, "lifetimeMs": 120000})
        if args["id"] is None:
            return _answer(request, _status(None))
        return _answer(request, _status(t1_states.pop(0) if args["id"] == "t1"
                                        else t2_states.pop(0)))

    emits: list[str] = []
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        _offer_phone_login(client, BASE, emit=emits.append, sleep=lambda _s: None,
                           qr_style="plain", show_link=True, server_running=lambda: True)

    assert create_count == 2
    assert "QR code expired - generating a new one..." in emits
    assert sum("##" in line for line in emits) == 2
    assert any(TICKET_URL_1 in line for line in emits)
    assert any(TICKET_URL_2 in line for line in emits)
    assert emits[-1] == "Press Ctrl+C to stop the web host."


def test_offer_phone_login_reports_host_exit():
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if body["method"] == "remoteConnection/create":
            return _answer(request, {"id": "t1", "url": TICKET_URL_1, "lifetimeMs": 120000})
        return _answer(request, _status("pending"))

    emits: list[str] = []
    checks = 0

    def running() -> bool:
        nonlocal checks
        checks += 1
        return checks == 1

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(DshConnectError, match="stopped unexpectedly"):
            _offer_phone_login(client, BASE, emit=emits.append, sleep=lambda _s: None,
                               qr_style="plain", show_link=False,
                               server_running=running)
    assert checks == 2


def test_cli_dsh_qr_forwards_options(monkeypatch):
    captured: dict[str, Any] = {}

    def fake_run(**kwargs: Any) -> None:
        captured.update(kwargs)

    monkeypatch.setattr(dsh_connect, "run_dsh_qr", fake_run)
    result = runner.invoke(cli.app, [
        "dsh-qr", "--host", "192.168.1.20", "--port", "3123",
        "--show-link", "--qr-style", "plain",
    ])
    assert result.exit_code == 0, result.output
    assert captured == {
        "host": "192.168.1.20", "port": 3123, "dsh": None, "show_link": True,
        "qr_style": "plain",
    }


def _help_has_qr_options(output: str) -> bool:
    # Rich may color the "--" prefix separately when GITHUB_ACTIONS forces color.
    plain = re.sub(r"\x1b\[[0-9;]*m", "", output)
    return all(
        re.search(rf"(?<![\w-]){re.escape(option)}(?![\w-])", plain) is not None
        for option in ("--qr-style", "--show-link")
    )


def test_cli_dsh_qr_help_and_error_handling(monkeypatch):
    help_result = runner.invoke(cli.app, ["dsh-qr", "--help"])
    assert help_result.exit_code == 0
    assert _help_has_qr_options(help_result.output), help_result.output

    def fail(**kwargs: Any) -> None:
        raise DshConnectError("synthetic failure")

    monkeypatch.setattr(dsh_connect, "run_dsh_qr", fail)
    result = runner.invoke(cli.app, ["dsh-qr"])
    assert result.exit_code == 1
    assert "synthetic failure" in result.output


def test_run_dsh_qr_launches_the_isolated_phone_host(tmp_path, monkeypatch):
    monkeypatch.setenv("DSH_HOME", str(tmp_path / "dsh"))
    executable = tmp_path / "synthetic-dsh"
    executable.write_text("", encoding="ascii")
    desktop_path = tmp_path / "dsh" / "storages" / "workspace.json"
    desktop_path.parent.mkdir(parents=True)
    desktop_path.write_text(json.dumps(_workspace_store({
        "desk-alpha": _workspace_record(r"C:\Work\alpha", "Alpha", ["session-desk-alpha"]),
    })), encoding="utf-8")
    captured: dict[str, Any] = {}

    class FakeHost:
        def __init__(
            self, launch: LaunchCommand, startup_timeout: float, *,
            expected_host: str, expected_port: int,
        ) -> None:
            assert expected_host == "192.168.1.20" and expected_port == 3123
            captured["launch"] = launch
            self.base_url = BASE
            self.proc = None

        def __enter__(self) -> "FakeHost":
            return self

        def __exit__(self, *_exc: object) -> None:
            return None

        def token_url(self) -> str:
            return BASE + "?token=synthetic"

        def poll(self) -> int:
            return 0

    monkeypatch.setattr(dsh_connect, "DshWebHost", FakeHost)
    monkeypatch.setattr(dsh_connect, "_open_owner_client",
                        lambda _url: nullcontext(object()))
    monkeypatch.setattr(dsh_connect, "_offer_phone_login",
                        lambda *_args, **_kwargs: None)
    emitted: list[str] = []

    with pytest.raises(DshConnectError, match="stopped"):
        dsh_connect.run_dsh_qr(
            host="192.168.1.20", port=3123, dsh=executable,
            out=emitted.append, sleep=lambda _seconds: None,
        )

    launch = captured["launch"]
    overlay = tmp_path / "dsh" / "agentops-phone" / "cordis.patch.yml"
    assert launch.argv[3:6] == ("--patch", str(overlay), "--host")
    rows = yaml.safe_load(overlay.read_text(encoding="utf-8"))
    assert [row["id"] for row in rows] == ["session-persistence-jsonl", "storage-json"]
    assert any(str(overlay.parent) in line for line in emitted)
    phone = json.loads((overlay.parent / "storages" / "workspace.json").read_text(encoding="utf-8"))
    assert phone["global"]["workspaceIds"] == ["desk-alpha"]
    assert phone["tables"]["workspaces"]["desk-alpha"]["sessionIds"] == []
    assert any("Phone lists 1 Desktop workspace(s)." in line for line in emitted)
    assert not (overlay.parent / ".host-active").exists()


def test_run_dsh_qr_refuses_occupied_phone_state_before_writes(tmp_path, monkeypatch):
    root = tmp_path / "phone"
    root.mkdir()
    (root / ".host-active").mkdir()
    workspace = root / "workspace.fixture"
    workspace.write_bytes(b"synthetic owner state")
    monkeypatch.setattr(dsh_connect, "phone_state_root", lambda: root)
    monkeypatch.setattr(dsh_connect, "find_dsh", lambda _: tmp_path / "synthetic-dsh")

    def unexpected(*_args, **_kwargs):
        pytest.fail("busy phone state must not be prepared, mirrored, or started")

    monkeypatch.setattr(dsh_connect, "prepare_phone_overlay", unexpected)
    monkeypatch.setattr(dsh_connect, "mirror_desktop_workspaces", unexpected)
    monkeypatch.setattr(dsh_connect, "DshWebHost", unexpected)
    with pytest.raises(DshConnectError, match="already in use"):
        dsh_connect.run_dsh_qr(host="192.168.1.20", qr_style="plain")
    assert workspace.read_bytes() == b"synthetic owner state"
    assert (root / ".host-active").is_dir()


@pytest.mark.parametrize("still_alive", [False, True])
def test_run_dsh_qr_holds_claim_through_teardown(tmp_path, monkeypatch, still_alive):
    root = tmp_path / "phone"
    marker = root / ".host-active"
    monkeypatch.setattr(dsh_connect, "phone_state_root", lambda: root)
    monkeypatch.setattr(dsh_connect, "find_dsh", lambda _: tmp_path / "synthetic-dsh")

    class FakeHost:
        proc = object()
        base_url = BASE

        def __init__(self, *_args, **_kwargs):
            assert marker.is_dir()

        def __enter__(self):
            assert marker.is_dir()
            return self

        def __exit__(self, *_exc):
            assert marker.is_dir()
            with pytest.raises(DshConnectError, match="already in use"):
                with dsh_connect._claim_phone_state(root):
                    pytest.fail("second owner entered during teardown")

        def token_url(self):
            return BASE + "?token=synthetic"

        def poll(self):
            return None if still_alive else 0

    def interrupt(*_args, **_kwargs):
        assert marker.is_dir()
        raise KeyboardInterrupt()

    monkeypatch.setattr(dsh_connect, "DshWebHost", FakeHost)
    monkeypatch.setattr(dsh_connect, "_open_owner_client", lambda _url: nullcontext(object()))
    monkeypatch.setattr(dsh_connect, "_offer_phone_login", interrupt)
    with pytest.raises(KeyboardInterrupt):
        dsh_connect.run_dsh_qr(host="192.168.1.20", qr_style="plain", out=lambda _: None)
    assert marker.exists() is still_alive


def test_web_host_parses_url_privately_and_stops_child():
    script = (
        "import sys, time\n"
        "print('dsh web: listening on 192.168.1.50 over plain HTTP', flush=True)\n"
        "print('\\x1b[36mdsh web: http://192.168.1.50:4321/?token=synthetic-secret"
        "\\x1b[0m', flush=True)\n"
        "time.sleep(30)\n"
    )
    launch = LaunchCommand(argv=(sys.executable, "-u", "-c", script))
    host = DshWebHost(launch, expected_host="192.168.1.50", expected_port=4321, startup_timeout=15)
    with host:
        assert host.base_url == "http://192.168.1.50:4321/"
        assert host.token_url().endswith("?token=synthetic-secret")
        assert host.poll() is None
    proc = host.proc
    assert proc is not None and proc.poll() is not None


def test_web_host_redacts_launch_token_on_early_exit():
    script = (
        "import sys\n"
        "print('listen EADDRINUSE: synthetic address already in use', flush=True)\n"
        "sys.exit(3)\n"
    )
    host = DshWebHost(LaunchCommand(argv=(sys.executable, "-u", "-c", script)),
                      expected_host="192.168.1.50", expected_port=4321, startup_timeout=15)
    with pytest.raises(DshConnectError) as error:
        with host:
            pass
    assert "exited during startup (code 3)" in str(error.value)
    assert "port is in use" in str(error.value)
    assert host.proc is not None and host.proc.poll() is not None
    assert "synthetic-secret" not in dsh_connect._redact(
        "dsh web: http://192.168.1.50:4321/?token=synthetic-secret&x=1"
    )


def test_web_host_timeout_stops_child():
    script = "import time; time.sleep(30)"
    host = DshWebHost(LaunchCommand(argv=(sys.executable, "-u", "-c", script)),
                      expected_host="192.168.1.50", expected_port=4321, startup_timeout=0.4)
    with pytest.raises(DshConnectError, match="did not become ready"):
        with host:
            pass
    proc = host.proc
    assert proc is not None and proc.poll() is not None

@pytest.mark.parametrize("location", [
    "http://192.0.2.99:3080/",
    "https://192.168.1.20:3080/",
    "http://192.168.1.20:3081/",
])
def test_owner_login_rejects_cross_origin_redirect(monkeypatch, location):
    real_client = httpx.Client
    seen = []

    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(303, headers={"Location": location})

    def factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(dsh_connect.httpx, "Client", factory)
    with pytest.raises(DshConnectError):
        with _open_owner_client(BASE + "?token=synthetic-launch"):
            pytest.fail("cross-origin login admitted")
    assert seen == [BASE + "?token=synthetic-launch"]


@pytest.mark.parametrize("url,host,port,accepted", [
    (BASE + "?token=synthetic", "192.168.1.20", 3080, True),
    ("http://127.0.0.1:3080/?token=synthetic", "192.168.1.20", 3080, True),
    ("http://192.168.1.20:4321/?token=synthetic", "192.168.1.20", 0, True),
    ("http://192.0.2.99:3080/?token=synthetic", "192.168.1.20", 3080, False),
    ("http://192.168.1.20:3081/?token=synthetic", "192.168.1.20", 3080, False),
    ("http://fixture.invalid:3080/?token=synthetic", "192.168.1.20", 3080, False),
    (BASE + "?token=one&token=two", "192.168.1.20", 3080, False),
])
def test_owner_advertisement_binding(url, host, port, accepted):
    assert (dsh_connect._admit_owner_url(url, host, port) is not None) is accepted

@pytest.mark.parametrize("url,admitted", [
    ("http://192.168.1.20:3080/?token=fixture-marker", True),
    ("http://192.168.1.20:3080/?%74oken=fixture-marker", True),
    ("http://192.0.2.10:3080/?token=fixture-marker", False),
    ("http://fixture.invalid:3080/?token=fixture-marker", False),
])
def test_owner_stdout_diagnostics_never_retain_advertised_url(url, admitted):
    host = DshWebHost(LaunchCommand(argv=("fixture",)),
                      expected_host="192.168.1.20", expected_port=3080)
    host.proc = SimpleNamespace(stdout=io.StringIO("listen EADDRINUSE " + url + "\n"))
    host._read_output()
    diagnostic = host._startup_failure(3)
    assert host._ready.is_set() is admitted
    assert "fixture-marker" not in diagnostic
    assert url not in diagnostic
    assert "<redacted-url>" in diagnostic
    assert "port is in use" in diagnostic
