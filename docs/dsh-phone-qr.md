# One-command phone QR login for DeepSeek Harness

`agentops dsh-qr` starts a DeepSeek Harness (DSH) web host on this computer,
prints a one-use login QR for the phone browser, and keeps that host running in
the foreground. It is an agent-ops CLI command, not a DSH plugin. It calls the
installed DSH's own `remoteConnection/create` owner RPC instead of inventing a
second login credential.

The tested layout is the Windows Desktop installation of DSH `0.3.0-rc.4`:

```powershell
uv run agentops dsh-qr
```

Keep the terminal open while using the phone. The command prints
`[ok] Phone signed in.` after the ticket is consumed; `Ctrl+C` stops the web
host. While the command is running, a ticket that expires is replaced
automatically, so the latest QR in the window is the current one.

## What happens

1. The LAN IPv4 address is taken from the interface for the default route (or
   from `--host`). Loopback, wildcard, multicast, and hostnames are rejected.
2. DSH starts as `dsh --profile web --patch <overlay> --host <LAN-IP> --port <port> --no-open`.
   The generated overlay redirects the JSONL session store and the durable
   workspace/projection storage to `$DSH_HOME/agentops-phone/{sessions,storages}`.
   On the Windows Desktop install, the bundled `dsh.cmd` is bypassed in favour
   of its direct Electron-as-Node argv so that stopping this command also stops
   the real listener. DSH may initialize `$DSH_HOME/profiles/web` on first use.
3. Before starting that Host, the command reads the Desktop workspace registry
   at `$DSH_HOME/storages/workspace.json` and copies its workspace paths,
   titles and order into the phone workspace store. Only workspace metadata is
   copied; Desktop session membership stays out. See
   [Desktop workspaces on the phone](#desktop-workspaces-on-the-phone).
4. The launch URL's token is read from the child's stdout only in memory. The
   command uses it to sign in as owner over HTTP on the computer, then calls
   `remoteConnection/create`. Neither the launch token nor the returned ticket
   URL is written to disk or passed as a command-line argument.
5. The returned one-use invitation URL is drawn in the terminal. DSH gives the
   ticket a two-minute default lifetime. The command polls
   `remoteConnection/status` and redraws after expiry, or reports success when
   the ticket is consumed.
6. After sign-in the phone browser holds a DSH owner session cookie. The web
   host stays running until this command receives `Ctrl+C` or the host exits.

## Desktop workspaces on the phone

The phone-facing Host shares the installed profile, sign-in, model settings,
skills and caches under `$DSH_HOME`. Its mutable session logs and storage still
live separately in `$DSH_HOME/agentops-phone/sessions` and
`$DSH_HOME/agentops-phone/storages`.

Only one `agentops dsh-qr` instance can use a phone store at a time. It claims
that local store before preparing the overlay or mirroring workspaces, and
holds the reservation through Host teardown. Stop phone Hosts started with
older versions before upgrading; they do not recognize this reservation.
After an abrupt exit or unconfirmed shutdown, the empty `.host-active`
directory may remain. Do not remove it until you have confirmed that no phone
Host is running against that store. Remove only that empty reservation
directory, never the workspace or session data. The reservation coordinates
this launcher, not unrelated processes writing the same files.

Each `dsh-qr` start reads the Desktop workspace registry at
`$DSH_HOME/storages/workspace.json` and mirrors its workspaces into the phone
registry: each Desktop project's path, title and timestamps are copied, in
Desktop order. Every newly imported workspace starts with an empty
phone-local session list. Desktop `sessionIds`, archived-session sets and
pinned-session sets are never copied. The phone therefore lists the same
projects as the Desktop window, and selecting one starts a new Session in
that folder on the phone. That conversation is phone-only and does not appear
in the Desktop window.

The phone keeps its own workspace file because DSH's JSON storage has no
cross-process write locking. On later starts, Desktop titles and order are
re-applied and newly added Desktop workspaces are imported. Existing phone
records keep their id and phone session membership. Phone-only workspaces
remain after the Desktop entries. Deleting a workspace on Desktop does not
remove its phone copy, and a phone-side rename of an imported entry is
overwritten from Desktop on the next start. If either workspace file is
missing, malformed, or has an unfinished mutation, the command leaves the
phone store untouched and continues with the workspace list already there.

Conversations are still never shared. DSH permits one live writer per Session.
When a second Host shares the same Session directory, it sees a turn still
running in the first Host as an unfinished stored turn and closes a copy of it
with an `interrupted` ending. The phone then shows "Task stopped" while the
original Desktop Host keeps working. With the overlay, the phone Host never
attaches to a Desktop-owned Session, and a phone Session cannot be shown as
stopped in the Desktop window either. Desktop conversations are not listed on
the phone, and phone sessions are not listed on the Desktop. Seeing and driving
one live session from both Host processes at once is not supported by DSH
`0.3.0-rc.4`; the command does not fall back to the unsafe shared store.

## Connection requirements

- The phone and computer must reach each other, normally by the same Wi-Fi.
  Use the computer's LAN IP, for example `192.168.1.20` from `ipconfig`; do not
  use `127.0.0.1` or `localhost` on the phone.
- If Windows Firewall prompts, allow the DSH host on **Private** networks only.
- If the computer has several adapters (VPN, virtual switches, WSL), pass the
  Wi-Fi/Ethernet IPv4 explicitly: `uv run agentops dsh-qr --host 192.168.1.20`.
- The default listener port is `3080`. If it is occupied use `--port 0` to let
  the OS pick a free port, or pass another explicit port.

## Options

| Option | Meaning |
|---|---|
| `--host <IPv4-or-IPv6>` | Concrete non-loopback local address for the phone to reach; auto-detected by the default route when omitted. |
| `--port <0..65535>` | Listener port, default `3080`; `0` lets the OS pick a free port. |
| `--dsh <path>` | `dsh`/`dsh.cmd` launcher when auto-discovery is not right. Auto-discovery checks `dsh` on `PATH`, then the standard Windows Desktop install path. |
| `--qr-style auto\|ansi\|plain` | `auto` uses explicit white/black ANSI half blocks on a capable terminal, otherwise ASCII `##` on the terminal background. Both render a four-module quiet zone. |
| `--show-link` | Also print the raw one-use ticket URL for manual copying. It is the same secret as the QR. |

The QR is a `remoteConnection/create` invitation, not a launch-token link. It
is single use and short lived. If the phone camera app opens the URL in a
browser that does not share cookies with another installed browser, sign in
again from the browser you actually want to use.

## Security and scope

- A signed-in DSH browser has **owner** access to this web host: it can use the
  chat, tools and workspaces available there. Treat the QR and `--show-link`
  output as a password. Do not share a screenshot or terminal history while the
  ticket is valid.
- This tool starts DSH with a plain-HTTP listener on the LAN. Traffic,
  including the DSH cookie, is not encrypted on that link. Use trusted Wi-Fi,
  and do not port-forward the listener or expose it to the Internet.
- It does not configure TLS, a reverse proxy, a VPN or a tunnel. For access
  outside the trusted LAN, use an encrypted private network or an HTTPS
  deployment of DSH as described in the DSH `dsh-web-app` and
  `dsh-client-remote-connection` package documentation. DSH supplies no
  wake-up: the computer and this command must stay running.
- The web UI is the DSH web profile, separate from the Desktop window's
  loopback URL and mutable stores. Starting it reads the Desktop workspace
  registry to seed the phone list but writes only the phone state and the web
  profile's own DSH files; it does not change the Desktop window, its
  sessions, or its config.
- If the terminal is force-closed instead of using `Ctrl+C`, check for a
  leftover DSH web process before starting another listener.

## Verification evidence

Risk classification: **L3** (this command opens an owner-level browser login
over the network and handles credentials).

Invariants and how they were checked on 2026-12-21, Windows, Python 3.12:

- The QR is a real QR Code (Model 2) byte-mode symbol: `tests/test_dsh_qr.py`
  pins known-answer matrices that were independently decoded with zxing-cpp.
  During development the encoder was also decoded by zxing-cpp across ECC
  levels L/M/Q/H and version boundaries through version 40 (177 modules, 2331
  byte-mode bytes at level M accepted; 2332 rejected). Those extra fuzz inputs
  used a temporary decoder target, not a project dependency.
- The terminal ANSI half-block rendering was reconstructed to a bitmap and
  decoded to the exact input URL; the plain rendering has an explicit
  four-module quiet zone.
- Invitation handling is checked against a mocked HTTP transport: RPC envelope
  and `Origin`, owner launch-token login and redirect cookie, `available` and
  unavailable deployments, pending→used, expiry→new ticket, and host-exit
  handling. Negative controls cover loopback/wildcard/hostname rejection,
  unavailable deployment, malformed invitation records, non-200 API responses,
  RPC refusal, and a failed launch-token exchange. No credential URL appears
  in response-error text.
- A real integration run against the installed DSH `0.3.0-rc.4` on Windows
  (`dsh --profile web` on the detected LAN address) exercised the whole path:
  the rendered plain QR was decoded with zxing-cpp 3.2.2 to the issued ticket
  URL; an independent fresh HTTP client exchanged that credential
  (`POST ?login=qr`, `text/plain`, 204 + cookie), loaded the authenticated
  owner page (200) and called `remoteConnection/status` successfully; replaying
  the credential returned 410; after the simulated `Ctrl+C`, the port was no
  longer listening. The test process was Python, not a physical phone.
- A second real run with a temporary `DSH_HOME` and the generated `--patch`
  overlay booted `dsh --profile web` with `--dump-config` showing the redirected
  `session-persistence-jsonl` and `storage-json` roots. The Host started and
  wrote `workspace.json` under `$DSH_HOME/agentops-phone/storages`; no shared
  `$DSH_HOME/sessions` directory was created.
- Workspace mirroring is covered by unit tests in `tests/test_dsh_qr.py`: a
  fresh phone store receives every Desktop path, title, timestamp and order
  with an empty `sessionIds` list; Desktop session ids, archive sets and pins
  never enter the phone store; an existing phone workspace keeps its id and
  session membership; a second run is byte-identical; malformed, foreign-version
  and pending-mutation stores are left untouched.
- A real 2026-12-21 run against installed DSH `0.3.0-rc.4` used a temporary
  `DSH_HOME`, two synthetic Desktop workspace records and the generated
  overlay. The phone Host booted, the owner page returned 200, and
  `workspace/create` for each mirrored directory returned `created: false`
  with the mirrored ids and titles (`desk-alpha`, `desk-beta`) and empty
  `sessionIds`; both Desktop and phone stores were unchanged after exit. The
  negative control omitted the mirror: the same call returned `created: true`
  with a fresh id and the folder-derived title, showing the probe detects the
  missing Desktop workspace. No Desktop Session was created or attached.

Commands and results:

```text
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_dsh_qr.py  # 42 passed
.venv\Scripts\ruff.exe check --no-cache src/agentops/dsh_connect.py tests/test_dsh_qr.py  # passed
.venv\Scripts\mypy.exe --cache-dir <writable-temp-dir> src/agentops/dsh_connect.py  # passed
```

The direct project-venv commands above were used because this session's
sandbox denied access to uv's shared cache and the repository cache directories.
A broader `pytest -m "not e2e"` run reached 647 passed and 16 skipped; its 5
failures and 28 setup errors were all `git clone --no-local` operations in
temporary directories denied by that sandbox, outside this change. The full
suite was therefore not green in this environment.

Formal-verification assessment: the security boundary is upstream DSH's
credential issuance/redemption and the OS network stack, not a new protocol in
this command. No new formal claim is made here; the small tool state machine is
exercised by the positive and negative integration/unit tests above. The
upstream DSH package is left unchanged and pinned to the installed
`0.3.0-rc.4` RPC and workspace-store shapes; a different DSH major/minor needs
re-verification.
