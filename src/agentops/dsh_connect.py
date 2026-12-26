"""Start a local DSH Web host and print a one-use phone login QR.

The phone-facing credential is minted by DSH's own ``remoteConnection/create``
RPC over the loopback-authenticated owner session.  This tool never prints the
Host launch token and never writes the invitation credential to disk.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit, urlunsplit

import httpx
import yaml

from agentops.qr import QrCode, encode_qr

DEFAULT_PORT = 3080
DEFAULT_STARTUP_TIMEOUT = 90.0
_QR_CHARS = "auto", "ansi", "plain"
_URL_RE = re.compile(r"https?://\S+")
_ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_TOKEN_QUERY_RE = re.compile(r"([?&]token=)[^&\s\"']+", re.IGNORECASE)
PHONE_STATE_DIRNAME = "agentops-phone"
_WORKSPACE_STORE_VERSION = 2


class DshConnectError(RuntimeError):
    """A fixed, secret-free explanation of why the phone connection failed."""


@dataclass(frozen=True)
class LaunchCommand:
    argv: tuple[str, ...]
    env_overrides: tuple[tuple[str, str], ...] = ()
    tree_kill: bool = False


@dataclass(frozen=True)
class QrTicket:
    id: str
    url: str
    lifetime_ms: int


@dataclass(frozen=True)
class WorkspaceMirrorResult:
    """Outcome of importing the Desktop workspace list into the phone store."""

    total: int = 0
    added: int = 0
    problem: str | None = None


def validate_connect_host(host: str) -> str:
    """Require a concrete non-loopback IP literal, as DSH's QR feature does."""
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        raise DshConnectError(
            "--host must be a concrete LAN IP address (for example 192.168.1.20), not a hostname."
        ) from None
    if address.is_loopback or address.is_unspecified or address.is_multicast:
        raise DshConnectError(
            "The phone needs a reachable LAN IP; loopback/0.0.0.0/multicast "
            "cannot be used for QR login."
        )
    return host


def default_lan_ipv4() -> str:
    """Return the address the default route would use, without sending packets."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))
        address = str(probe.getsockname()[0])
    except OSError:
        address = ""
    finally:
        probe.close()
    try:
        address_obj = ipaddress.ip_address(address)
    except ValueError:
        address_obj = None
    if address_obj is None or address_obj.is_loopback or address_obj.is_unspecified:
        raise DshConnectError(
            "Could not auto-detect the LAN IP. Run `ipconfig`, then pass --host <IP>."
        )
    return address


def find_dsh(explicit: Path | None = None) -> Path:
    """Find the DSH CLI: explicit path, PATH, then the Windows Desktop install."""
    if explicit is not None:
        candidate = Path(explicit).expanduser()
        if candidate.is_file():
            return candidate.resolve()
        found = shutil.which(str(explicit))
        if found:
            return Path(found).resolve()
        raise DshConnectError("The DSH command passed to --dsh was not found.")
    found = shutil.which("dsh")
    if found:
        return Path(found).resolve()
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidate = (
            Path(local_app_data) / "Programs" / "DeepSeek Harness" / "resources"
            / "runtime" / "cli" / "bin" / "dsh.cmd"
        )
        if candidate.is_file():
            return candidate
    raise DshConnectError(
        "DSH was not found. Put the DSH CLI on PATH or pass --dsh <path>."
    )


def _desktop_launch(dsh_command: Path, web_args: list[str]) -> LaunchCommand | None:
    """Launch the Desktop-bundled dsh.cmd directly through Electron-as-Node.

    Going through cmd.exe would survive a terminate() of the wrapper and leave
    the web listener running; this direct argv lets stop() end the real Host.
    """
    try:
        resolved = dsh_command.resolve()
        if resolved.name.lower() != "dsh.cmd":
            return None
        app_root = resolved.parents[4]
    except (OSError, IndexError):
        return None
    executable = app_root / "DeepSeek Harness.exe"
    archive = app_root / "resources" / "app.asar"
    cli_js = (
        app_root / "resources" / "app.asar" / "dsh" / "node_modules" / "@deepseek-ai"
        / "dsh-desktop-host" / "lib" / "cli.js"
    )
    if not executable.is_file() or not archive.is_file():
        return None
    return LaunchCommand(
        argv=(str(executable), "--expose-internals", str(cli_js), *web_args),
        env_overrides=(("ELECTRON_RUN_AS_NODE", "1"),),
    )


def _dsh_home() -> Path:
    configured = os.environ.get("DSH_HOME", "").strip()
    return Path(configured).expanduser() if configured else Path.home() / ".dsh"


def phone_state_root() -> Path:
    """Return the private session/workspace store for the phone-facing Host.

    The desktop and phone Hosts share ``$DSH_HOME`` for the installed profile
    and account credentials, but they must not share mutable session state:
    DSH allows one live writer per Session.  A second Host that cold-reads the
    same Session cannot see that writer and synthesizes an interrupted turn,
    which is shown as "Task stopped" while the original Host keeps running.
    """
    return _dsh_home() / PHONE_STATE_DIRNAME


def _empty_workspace_store() -> dict[str, Any]:
    return {
        "unit": {"name": "workspace", "version": _WORKSPACE_STORE_VERSION},
        "global": {
            "initialized": True,
            "workspaceIds": [],
            "archivedSessionIds": [],
            "pinnedSessionIds": [],
        },
        "tables": {"workspaces": {}},
    }


def _read_workspace_store(store_path: Path) -> dict[str, Any]:
    """Parse the one workspace unit shape DSH 0.3.0-rc.4 persists.

    Any deviation makes the caller skip the mirror instead of writing a store
    the Host would reject at startup.  Error text stays generic: it is shown
    in the terminal and must not echo local paths or session identifiers.
    """
    try:
        raw: Any = json.loads(store_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        raise ValueError("workspace store is unreadable") from None
    if not isinstance(raw, dict):
        raise ValueError("workspace store is not an object")
    unit = raw.get("unit")
    if (
        not isinstance(unit, dict)
        or unit.get("name") != "workspace"
        or unit.get("version") != _WORKSPACE_STORE_VERSION
    ):
        raise ValueError("workspace store has an unsupported format")
    state = raw.get("global")
    tables = raw.get("tables")
    if not isinstance(state, dict) or not isinstance(tables, dict):
        raise ValueError("workspace store is incomplete")
    if not isinstance(state.get("initialized"), bool):
        raise ValueError("workspace store has an invalid initialized flag")
    if state.get("pendingMutation") is not None:
        raise ValueError("workspace store has an unfinished mutation")
    default_id = state.get("defaultWorkspaceId")
    if default_id is not None and not isinstance(default_id, str):
        raise ValueError("workspace store has an invalid default workspace")
    ids = state.get("workspaceIds")
    workspaces = tables.get("workspaces")
    if not isinstance(ids, list) or not all(isinstance(item, str) for item in ids):
        raise ValueError("workspace store has an invalid order")
    if len(set(ids)) != len(ids):
        raise ValueError("workspace store repeats a workspace id")
    if not isinstance(workspaces, dict):
        raise ValueError("workspace store has no workspace table")
    if set(ids) != set(workspaces):
        raise ValueError("workspace store order does not match its records")
    for key in ("archivedSessionIds", "pinnedSessionIds"):
        value = state.get(key, [])
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError("workspace store has invalid session sets")
    paths: set[str] = set()
    sessions: set[str] = set()
    for workspace_id, record in workspaces.items():
        if not isinstance(workspace_id, str) or not isinstance(record, dict):
            raise ValueError("workspace store has an invalid record")
        record_path = record.get("path")
        title = record.get("title")
        member_ids = record.get("sessionIds")
        created_at = record.get("createdAt")
        updated_at = record.get("updatedAt")
        if (
            not isinstance(record_path, str)
            or not record_path
            or not isinstance(title, str)
            or not isinstance(member_ids, list)
            or not all(isinstance(item, str) for item in member_ids)
            or not isinstance(created_at, str)
            or not isinstance(updated_at, str)
        ):
            raise ValueError("workspace store has an invalid record")
        if record_path in paths:
            raise ValueError("workspace store repeats a path")
        paths.add(record_path)
        for session_id in member_ids:
            if session_id in sessions:
                raise ValueError("workspace store repeats a session")
            sessions.add(session_id)
    return raw


def _atomic_workspace_write(path: Path, document: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".workspace.", suffix=".tmp", dir=path.parent)
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(document, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def mirror_desktop_workspaces(root: Path | None = None) -> WorkspaceMirrorResult:
    """Seed the phone workspace list with the Desktop project directories.

    DSH has no cross-process locking for its workspace unit, so the phone Host
    must keep its own store.  This imports only project metadata (path, title,
    timestamps), with an empty phone-local session account for each new row.
    Desktop session membership, archived sets, and pins are never copied: phone
    conversations therefore stay phone-only while every Desktop workspace is
    selectable.  Existing phone records keep their id and session membership;
    their title follows Desktop, and phone-only entries stay after the Desktop
    order.  A Desktop removal is not propagated.  The phone store is replaced
    atomically and left untouched when either document is unavailable or
    invalid.
    """
    state = (root if root is not None else phone_state_root()).expanduser().resolve()
    source = state.parent / "storages" / "workspace.json"
    if not source.is_file():
        return WorkspaceMirrorResult()
    try:
        desktop = _read_workspace_store(source)
    except (OSError, ValueError):
        return WorkspaceMirrorResult(problem="Desktop workspace store could not be read")
    target = state / "storages" / "workspace.json"
    if target.exists():
        try:
            phone = _read_workspace_store(target)
        except (OSError, ValueError):
            return WorkspaceMirrorResult(problem="phone workspace store could not be read")
    else:
        phone = _empty_workspace_store()

    desktop_state = desktop["global"]
    desktop_table = desktop["tables"]["workspaces"]
    phone_state = phone["global"]
    phone_table = phone["tables"]["workspaces"]
    phone_order = list(phone_state["workspaceIds"])
    by_path = {record["path"]: workspace_id for workspace_id, record in phone_table.items()}
    desktop_to_phone: dict[str, str] = {}
    merged_order: list[str] = []
    added = 0
    changed = False
    for desktop_id in desktop_state["workspaceIds"]:
        record = desktop_table[desktop_id]
        path = record["path"]
        phone_id = by_path.get(path)
        if phone_id is None:
            phone_id = desktop_id if desktop_id not in phone_table else str(uuid.uuid4())
            phone_table[phone_id] = {
                "path": path,
                "title": record["title"],
                "sessionIds": [],
                "createdAt": record["createdAt"],
                "updatedAt": record["updatedAt"],
            }
            by_path[path] = phone_id
            added += 1
            changed = True
        elif phone_table[phone_id]["title"] != record["title"]:
            phone_table[phone_id]["title"] = record["title"]
            changed = True
        desktop_to_phone[desktop_id] = phone_id
        if phone_id not in merged_order:
            merged_order.append(phone_id)
    for phone_id in phone_order:
        if phone_id not in merged_order:
            merged_order.append(phone_id)
    for phone_id in phone_table:
        if phone_id not in merged_order:
            merged_order.append(phone_id)
    if merged_order != phone_order:
        phone_state["workspaceIds"] = merged_order
        changed = True
    if not phone_state["initialized"]:
        phone_state["initialized"] = True
        changed = True
    if not phone_state.get("defaultWorkspaceId"):
        desktop_default = desktop_state.get("defaultWorkspaceId")
        if isinstance(desktop_default, str) and desktop_default in desktop_to_phone:
            phone_state["defaultWorkspaceId"] = desktop_to_phone[desktop_default]
            changed = True
    total = len(desktop_state["workspaceIds"])
    if not changed:
        return WorkspaceMirrorResult(total=total, added=0)
    try:
        _atomic_workspace_write(target, phone)
    except OSError:
        return WorkspaceMirrorResult(problem="phone workspace store could not be written")
    return WorkspaceMirrorResult(total=total, added=added)


@dataclass
class _PhoneStateClaim:
    retain: bool = False


@contextmanager
def _claim_phone_state(root: Path) -> Iterator[_PhoneStateClaim]:
    """Hold exclusive ownership across setup, mirroring and supervised Host lifetime."""
    marker = root / ".host-active"
    try:
        root.mkdir(parents=True, exist_ok=True)
        marker.mkdir()  # Exclusive on a local filesystem; never steal a prior claim.
    except FileExistsError as exc:
        raise DshConnectError(
            "Phone state is already in use or a prior Host did not shut down cleanly."
        ) from exc
    except OSError as exc:
        raise DshConnectError("Phone state could not be reserved.") from exc
    claim = _PhoneStateClaim()
    try:
        yield claim
    finally:
        if not claim.retain:
            try:
                marker.rmdir()
            except OSError as exc:
                raise DshConnectError("Phone state reservation could not be released.") from exc


def prepare_phone_overlay(root: Path | None = None) -> Path:
    """Create ``cordis.patch.yml`` giving the phone Host its own mutable roots.

    Only the two mutable roots shared by every DSH Host are redirected.  The
    profile, credentials, skills and caches under the real DSH home stay in
    place, so the phone keeps the same signed-in models and settings without
    ever attaching to a Desktop-owned Session.
    """
    state = (root if root is not None else phone_state_root()).expanduser().resolve()
    sessions = state / "sessions"
    storages = state / "storages"
    sessions.mkdir(parents=True, exist_ok=True)
    storages.mkdir(parents=True, exist_ok=True)
    # Patch entries replace the whole config of the named row.  Both base rows
    # carry only this root field (dsh-base/cordis.patch.yml).
    rows = [
        {"id": "session-persistence-jsonl", "config": {"root": str(sessions)}},
        {"id": "storage-json", "config": {"root": str(storages)}},
    ]
    overlay = state / "cordis.patch.yml"
    overlay.write_text(
        "# Generated by `agentops dsh-qr`: keep phone Sessions and mutable\n"
        "# storage separate from other DSH Hosts that share this DSH_HOME.\n"
        + yaml.safe_dump(rows, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return overlay


def build_launch(
    dsh_command: Path, host: str, port: int, *, patch: Path | None = None
) -> LaunchCommand:
    """Build the DSH web invocation; the listener binds only one concrete IP."""
    web_args = ["--profile", "web"]
    if patch is not None:
        web_args.extend(["--patch", str(patch.expanduser().resolve())])
    web_args.extend(["--host", host, "--port", str(port), "--no-open"])
    if os.name == "nt":
        desktop = _desktop_launch(dsh_command, web_args)
        if desktop is not None:
            return desktop
        if dsh_command.suffix.lower() in (".cmd", ".bat"):
            # Unknown shell wrappers are not equivalent to direct process argv.
            # The supported Desktop wrapper is resolved above without a shell.
            raise DshConnectError(
                "Unsupported DSH shell wrapper. Select a native DSH executable "
                "or a supported DeepSeek Harness Desktop installation."
            )
    return LaunchCommand(argv=(str(dsh_command), *web_args))


def _redact(line: str) -> str:
    # Never keep raw advertised HTTP URLs in diagnostic tails, even if malformed.
    line = re.sub(r"https?://\S+", "<redacted-url>", line, flags=re.IGNORECASE)
    return _TOKEN_QUERY_RE.sub(r"\1<redacted>", line)


def _local_origin(url: str) -> tuple[str, ipaddress.IPv4Address | ipaddress.IPv6Address, int]:
    """Parse a literal IP origin without DNS, user information, or implicit redirects."""
    if any(ord(char) <= 32 or ord(char) == 127 for char in url):
        raise DshConnectError("DSH advertised an invalid local URL.")
    try:
        parsed = urlsplit(url)
        if (
            parsed.scheme not in ("http", "https")
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise ValueError("invalid origin")
        address = ipaddress.ip_address(parsed.hostname or "")
        port = parsed.port if parsed.port is not None else (443 if parsed.scheme == "https" else 80)
        if not 1 <= port <= 65535:
            raise ValueError("invalid port")
    except ValueError:
        raise DshConnectError("DSH advertised an invalid local URL.") from None
    return parsed.scheme, address, port


def _admit_owner_url(url: str, expected_host: str, expected_port: int) -> str | None:
    """Accept only token URLs on the selected local listener or literal loopback."""
    try:
        _, address, port = _local_origin(url)
        parsed = urlsplit(url)
        expected = ipaddress.ip_address(expected_host)
        if address != expected and address not in (
            ipaddress.ip_address("127.0.0.1"), ipaddress.ip_address("::1")
        ):
            return None
        if expected_port != 0 and port != expected_port:
            return None
        tokens = parse_qs(parsed.query, keep_blank_values=True).get("token", [])
        if len(tokens) != 1 or not tokens[0] or parsed.fragment:
            return None
    except (DshConnectError, ValueError):
        return None
    path = parsed.path or "/"
    if not path.endswith("/"):
        path += "/"
    return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


class DshWebHost:
    """Own one ``dsh --profile web`` child, capturing its launch URL privately."""

    def __init__(self, launch: LaunchCommand, *, expected_host: str, expected_port: int,
                 startup_timeout: float = DEFAULT_STARTUP_TIMEOUT):
        self.launch = launch
        self.expected_host = expected_host
        self.expected_port = expected_port
        self.startup_timeout = startup_timeout
        self.proc: subprocess.Popen[str] | None = None
        self.base_url: str | None = None
        self._token_url: str | None = None
        self._ready = threading.Event()
        self._eof = threading.Event()
        self._tail: deque[str] = deque(maxlen=12)
        self._thread: threading.Thread | None = None

    def __enter__(self) -> DshWebHost:
        try:
            self.start()
        except BaseException:
            self.stop()
            raise
        return self

    def __exit__(self, *_exc: object) -> None:
        self.stop()

    def start(self) -> None:
        env = os.environ.copy()
        for key, value in self.launch.env_overrides:
            env[key] = value
        self.proc = subprocess.Popen(
            list(self.launch.argv),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            bufsize=1,
        )
        self._thread = threading.Thread(
            target=self._read_output, name="dsh-phone-qr-output", daemon=True
        )
        self._thread.start()
        self._wait_until_ready()

    def _read_output(self) -> None:
        assert self.proc is not None
        stream = self.proc.stdout
        if stream is None:
            self._eof.set()
            return
        try:
            for raw in stream:
                clean = _ANSI_RE.sub("", raw).rstrip("\r\n")
                self._tail.append(_redact(clean)[:600])
                if self._ready.is_set():
                    continue
                for match in _URL_RE.finditer(clean):
                    candidate = match.group(0).rstrip(".,;)")
                    admitted = _admit_owner_url(candidate, self.expected_host, self.expected_port)
                    if admitted is None:
                        continue
                    self.base_url = admitted
                    self._token_url = candidate
                    self._ready.set()
                    break
        finally:
            self._eof.set()

    def _wait_until_ready(self) -> None:
        assert self.proc is not None
        deadline = time.monotonic() + self.startup_timeout
        while not self._ready.wait(timeout=0.1):
            code = self.proc.poll()
            if code is not None:
                self._eof.wait(timeout=1.0)
                raise DshConnectError(self._startup_failure(code))
            if time.monotonic() >= deadline:
                raise DshConnectError(
                    f"DSH web did not become ready within {self.startup_timeout:.0f} seconds."
                )

    def _startup_failure(self, code: int) -> str:
        detail = " | ".join(self._tail)
        hint = ""
        lowered = detail.lower()
        if "eaddrinuse" in lowered or "address already in use" in lowered:
            hint = " The port is in use; try --port 0 (any free port) or another port."
        elif "eaddrinuse" not in lowered and "listen" in lowered:
            hint = " Check that --host is an IP of this machine."
        suffix = f" Log: {detail}" if detail else ""
        return f"DSH web exited during startup (code {code}).{hint}{suffix}"

    def token_url(self) -> str:
        if self._token_url is None:
            raise DshConnectError("DSH web has not advertised a login URL yet.")
        return self._token_url

    def stop(self) -> None:
        proc = self.proc
        if proc is None:
            return
        if proc.poll() is None:
            if self.launch.tree_kill and os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            else:
                proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
        if self._thread is not None:
            self._thread.join(timeout=1.0)

    def poll(self) -> int | None:
        return None if self.proc is None else self.proc.poll()


def _origin(base_url: str) -> str:
    parsed = urlsplit(base_url)
    return f"{parsed.scheme}://{parsed.netloc}"


def _rpc(client: httpx.Client, base_url: str, method: str, args: dict[str, Any]) -> Any:
    rpc_id = str(uuid.uuid4())
    message = {
        "type": "client-request",
        "rpcId": rpc_id,
        "method": method,
        "payload": {"args": args},
    }
    try:
        response = client.post(
            base_url + "api/" + method,
            json=message,
            headers={"Origin": _origin(base_url)},
            follow_redirects=False,
        )
    except httpx.HTTPError:
        raise DshConnectError("Could not call the local DSH web API.") from None
    if response.status_code != 200:
        raise DshConnectError(f"DSH API returned HTTP {response.status_code} for {method}.")
    try:
        envelope: Any = response.json()
    except ValueError:
        raise DshConnectError("DSH API returned a non-JSON response.") from None
    if (
        not isinstance(envelope, dict)
        or envelope.get("type") != "server-response"
        or envelope.get("rpcId") != rpc_id
        or not isinstance(envelope.get("result"), dict)
    ):
        raise DshConnectError("DSH API returned an invalid RPC envelope.")
    result = envelope["result"]
    if result.get("ok") is not True:
        error = result.get("error")
        code = error.get("code") if isinstance(error, dict) else "unknown"
        raise DshConnectError(f"DSH refused {method} ({code}).")
    return result.get("value")


@contextmanager
def _open_owner_client(token_url: str) -> Iterator[httpx.Client]:
    origin = _local_origin(token_url)
    with httpx.Client(
        follow_redirects=False,
        trust_env=False,
        timeout=httpx.Timeout(20.0),
    ) as client:
        try:
            first = client.build_request("GET", token_url)
            if _local_origin(str(first.url)) != origin:
                raise DshConnectError("DSH owner login URL normalization changed its origin.")
            response = client.send(first, follow_redirects=False)
            for _ in range(5):
                if not response.is_redirect:
                    break
                request = response.next_request
                if request is None or _local_origin(str(request.url)) != origin:
                    raise DshConnectError("DSH owner login attempted a different origin.")
                response = client.send(request, follow_redirects=False)
        except (httpx.HTTPError, httpx.InvalidURL, ValueError):
            raise DshConnectError("Local DSH owner login request failed.") from None
        if response.status_code != 200:
            raise DshConnectError(
                f"Local owner login with the launch token failed (HTTP {response.status_code})."
            )
        yield client


def _deployment_interval(client: httpx.Client, base_url: str) -> float:
    value = _rpc(client, base_url, "remoteConnection/status", {"id": None})
    if not isinstance(value, dict):
        raise DshConnectError("DSH returned an invalid remote-connection status.")
    availability = value.get("availability")
    if availability != "available":
        reason = {
            "unreachable-host": "advertised address is not reachable from the phone",
            "untrusted-host": "advertised address is not trusted by the Host",
        }.get(str(availability), str(availability))
        raise DshConnectError(f"DSH is not ready to create a QR code: {reason}.")
    poll = value.get("pollIntervalMs", 1000)
    seconds = float(poll) / 1000.0 if isinstance(poll, (int, float)) and poll > 0 else 1.0
    return max(0.25, min(seconds, 5.0))


def _create_ticket(client: httpx.Client, base_url: str) -> QrTicket:
    value = _rpc(client, base_url, "remoteConnection/create", {})
    if not isinstance(value, dict):
        raise DshConnectError("DSH returned an invalid invitation.")
    ticket_id = value.get("id")
    url = value.get("url")
    lifetime = value.get("lifetimeMs")
    if (
        not isinstance(ticket_id, str)
        or not ticket_id
        or not isinstance(url, str)
        or not url
        or not isinstance(lifetime, (int, float))
        or isinstance(lifetime, bool)
        or lifetime <= 0
    ):
        raise DshConnectError("DSH returned an invitation missing required fields.")
    return QrTicket(id=ticket_id, url=url, lifetime_ms=int(lifetime))


def _ticket_state(client: httpx.Client, base_url: str, ticket_id: str) -> str:
    value = _rpc(client, base_url, "remoteConnection/status", {"id": ticket_id})
    if not isinstance(value, dict):
        raise DshConnectError("DSH returned an invalid invitation status.")
    state = value.get("ticket")
    if state not in {"pending", "none", "used", "expired", "cancelled", "replaced"}:
        raise DshConnectError("DSH returned an unknown invitation status.")
    return str(state)


def _resolve_style(style: str) -> str:
    if style not in _QR_CHARS:
        raise DshConnectError("--qr-style must be auto, ansi, or plain.")
    if style == "auto":
        if not sys.stdout.isatty():
            return "plain"
        try:
            "\u2580".encode(sys.stdout.encoding or "utf-8")
        except (LookupError, UnicodeEncodeError):
            return "plain"
        return "ansi"
    if style == "ansi":
        try:
            "\u2580".encode(sys.stdout.encoding or "utf-8")
        except (LookupError, UnicodeEncodeError):
            raise DshConnectError(
                "--qr-style ansi needs a terminal that can encode Unicode blocks; use plain."
            ) from None
    return style


def render_qr_terminal(code: QrCode, *, style: str = "auto") -> str:
    """Render a QR with a 4-module quiet zone, fitting an 80-column terminal.

    ``ansi`` uses explicit black/white 24-bit colours and half blocks so the
    polarity stays scannable on both dark and light terminal themes.  ``plain``
    is for captured output (dark modules as U+2588 on the terminal background).
    """
    resolved = _resolve_style(style)
    size = code.size
    border = 4
    total = size + 2 * border

    def dark_at(x: int, y: int) -> bool:
        if x < border or y < border or x >= border + size or y >= border + size:
            return False
        return code.modules[y - border][x - border]

    lines: list[str] = []
    if resolved == "plain":
        for y in range(total):
            row = ["  "] * total
            if border <= y < border + size:
                for x in range(size):
                    if code.modules[y - border][x]:
                        row[border + x] = "##"
            lines.append("".join(row))
        return "\n".join(lines)

    for top_y in range(0, total, 2):
        bottom_y = top_y + 1
        cells: list[str] = []
        for x in range(total):
            top = 0 if dark_at(x, top_y) else 255
            bottom = 0 if bottom_y < total and dark_at(x, bottom_y) else 255
            cells.append(
                f"\x1b[38;2;{top};{top};{top};48;2;{bottom};{bottom};{bottom}m▀"
            )
        lines.append("".join(cells) + "\x1b[0m")
    return "\n".join(lines)


def _offer_phone_login(
    client: httpx.Client,
    base_url: str,
    *,
    emit: Callable[[str], None],
    sleep: Callable[[float], None],
    qr_style: str,
    show_link: bool,
    server_running: Callable[[], bool],
) -> None:
    """Mint tickets until one is used, redrawing automatically on expiry."""
    interval = _deployment_interval(client, base_url)
    emit("Scan this QR code with your phone (same Wi-Fi as this computer):")
    emit("If Windows Firewall prompts, allow Private networks for this DSH host.")
    used = False
    while not used:
        ticket = _create_ticket(client, base_url)
        emit(render_qr_terminal(encode_qr(ticket.url), style=qr_style))
        emit(
            f"QR code expires in {round(ticket.lifetime_ms / 1000)} seconds; "
            "a new one is generated automatically."
        )
        if show_link:
            emit(f"Fallback link (also a login secret): {ticket.url}")
        emit("This QR grants owner access. Do not share a screenshot of this window.")
        emit("Keep this window open; press Ctrl+C to stop the web host.")
        while True:
            if not server_running():
                raise DshConnectError("DSH web stopped unexpectedly.")
            state = _ticket_state(client, base_url, ticket.id)
            if state == "used":
                used = True
                break
            if state != "pending":
                break
            sleep(interval)
        if not used:
            emit("QR code expired - generating a new one...")
    emit("[ok] Phone signed in. Keep this window open to use DSH.")
    emit("Press Ctrl+C to stop the web host.")


def run_dsh_qr(
    *,
    host: str | None = None,
    port: int = DEFAULT_PORT,
    dsh: Path | None = None,
    show_link: bool = False,
    qr_style: str = "auto",
    out: Callable[[str], None] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    startup_timeout: float = DEFAULT_STARTUP_TIMEOUT,
) -> None:
    """Run until Ctrl+C; keep the Host alive after the phone signs in."""
    if not 0 <= port <= 65535:
        raise DshConnectError("--port must be in 0..65535.")
    resolved_style = _resolve_style(qr_style)
    emit = out if out is not None else (lambda text: print(text, flush=True))
    selected_host = validate_connect_host(host if host is not None else default_lan_ipv4())
    command = find_dsh(dsh)
    root = phone_state_root().expanduser().resolve()
    with _claim_phone_state(root) as claim:
        phone_overlay = prepare_phone_overlay(root)
        mirrored = mirror_desktop_workspaces(root)
        launch = build_launch(command, selected_host, port, patch=phone_overlay)
        server = DshWebHost(launch, expected_host=selected_host, expected_port=port,
                            startup_timeout=startup_timeout)
        claim.retain = True
        try:
            with server:
                assert server.base_url is not None
                emit(f"DeepSeek Harness web is running at {server.base_url}")
                emit(
                    "Phone Sessions use their own store: "
                    f"{phone_overlay.parent}. Desktop Sessions are not attached to this Host."
                )
                if mirrored.problem is not None:
                    emit(f"Desktop workspaces were not synced: {mirrored.problem}.")
                elif mirrored.total:
                    emit(
                        f"Phone lists {mirrored.total} Desktop workspace(s). "
                        "Phone conversations stay separate from Desktop."
                    )
                with _open_owner_client(server.token_url()) as client:
                    _offer_phone_login(
                        client,
                        server.base_url,
                        emit=emit,
                        sleep=sleep,
                        qr_style=resolved_style,
                        show_link=show_link,
                        server_running=lambda: server.poll() is None,
                    )
                while server.poll() is None:
                    sleep(0.5)
                raise DshConnectError(f"DSH web stopped (code {server.poll()}).")
        finally:
            # Do not open a second writer if startup/teardown left the child alive.
            if server.proc is None or server.poll() is not None:
                claim.retain = False
