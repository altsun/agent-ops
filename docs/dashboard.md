# Local Agent Ops dashboard

For the separately gated phone dashboard, see the [private web dashboard](private-web-dashboard.md).

Run the read-only web dashboard on the computer where you use the CLI:

```sh
uv run agentops dashboard
uv run agentops dashboard --live
uv run agentops dashboard --live --from 2026-11-01 --to 2026-12-01
uv run agentops dashboard --live --review-file /path/to/local-review-sample.jsonl
uv run agentops dashboard --engineering-file docs/examples/engineering-synthetic.json
```

Open the URL printed in the terminal. It is private to the current server
session; do not copy it into chat, a shared bookmark, or a public tunnel.
Press Ctrl+C to stop. This is not a hosted or multi-user dashboard. There is no
automatic polling: reload when you want another read.

The default uses synthetic reports and no keyring, API, or database. To use
real data, launch locally with `--live` and existing Agent Ops report access.
The browser never gets the report token. The CLI process reads only the
existing usage and cost reports (and project labels for the project view).
Unknown usage and prices remain unknown. The cost pane is **API-equivalent**,
not subscription payments, and its event counts need not match the usage pane.
No balance checks that could record budget notices are performed. The optional
PR review pane summarizes an explicitly supplied local sample file and never
uploads it. Change groups by model, project or day in the browser.
The optional [Engineering Intelligence pane](engineering-intelligence.md) reads
a local PR snapshot without credentials, even in demo mode. Its source and
snapshot time are displayed separately from the token/cost reporting window.

The server binds only to `127.0.0.1` and generates an independent 256-bit URL
ticket per run. Only GET with the exact loopback Host, correct ticket, an allowed
group and same-origin/top-level navigation signals loads data. Non-GET requests
do not call loaders. The response has no scripts or remote assets, masks loader
errors, disables storing/cache, framing and Referrer, and does not log URLs.
Anyone with local access to your browser or terminal and the ticket can see the
dashboard. Do not use it on a shared or untrusted computer.

## Verification

```sh
PYTHONPATH=src python -m unittest discover -s tests -p 'test_dashboard.py' -v
```

The finite check compares actual request authorization with an independent rule
over all 864 combinations of path/query, Host, Origin, and Fetch Metadata classes.
Disabling the Origin guard produces a counterexample. Loopback HTTP tests verify
data is not loaded for disallowed requests, navigation selects the expected
group, and loader exceptions are masked. Presentation tests verify escaping,
preserved decimal strings, and that unknown values are not silently zeroed.
This covers the modeled classes and the tested local paths. It is not a claim
about production, browser process isolation, or security against a local user
who already knows the ticket.
