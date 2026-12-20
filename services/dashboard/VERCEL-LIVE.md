# Agent Ops real-data dashboard candidate

This is a separate **local candidate** layered over the synthetic Vercel pilot
described in [VERCEL.md](VERCEL.md). Do not deploy this package into that pilot.
The existing sample remains deployable from `services/dashboard/site` unchanged.
Real data is not enabled by the code or by this document.

## Scope and package

Use a distinct, owner-only Vercel project. Enable Vercel Authentication with
**All Deployments**, including the final production alias, before any live
environment variables are installed. Do not configure a public bypass or allow
another team member to gain access. Root and direct function paths must both be
protected. The adapter does not trust caller identity headers and does not
emulate Cloudflare Access. It relies on Vercel for authorization, and therefore
must not run in a public/shared project with credentials.

From the repository root run:

```sh
node services/dashboard/live-site/stage.mjs /absolute/path/to/new-empty-stage
```

The named path must not exist beforehand. Upload only the contents of that
directory as the project root, not the checkout. The eight-file allowlist in
`stage.mjs` contains one function, a local-only rewrite and robots exclusion,
the shared view/window/policy/client, and the existing checked-in standalone
response validator. No package dependencies, secrets, environment files, app
Worker binding or source checkout are required. Preserve a digest of the exact
staged file manifest when deploying, not just the Git commit ID.

Set these only in private server-side project settings for the deployment
whose authentication/ownership has been tested, never in the browser or a
public environment:

| Name | Required behavior |
|---|---|
| `AGENT_OPS_VERCEL_REPORT_MODE` | Absent or `synthetic` serves samples with no network. `live` requires validated config. All other values fail closed. |
| `AGENT_OPS_VERCEL_REPORT_HOST` | Verified operator-approved public HTTPS DNS name, lowercase, no port or path. |
| `AGENT_OPS_VERCEL_REPORT_ORIGIN` | Exactly `https://` plus that independently configured hostname. No redirect, credentials, path, port or query. |
| `AGENT_OPS_VERCEL_REPORT_TOKEN` | Dedicated, short-lived, revocable key issued by the existing reporting API with exactly `dashboard:read`, no device binding or other scopes. Do not reuse a producer, admin or report key. |

Live requests make exactly two fixed read-only GETs to the approved origin,
with a shared seven-second deadline, redirect mode `error`, one MiB maximum per
JSON response, exact output schema and window/metric/page checks. A failure in
either report returns a generic 503, never old or sample results. Responses
are private/no-store; API-equivalent figures are not actual subscription
expense. Do not enable analytics, or put keys/report contents in logs.

## Release gate

1. Verify who can access the Vercel project, its host and every deployed alias.
   Without credentials the root and direct function must remain unavailable;
   confirm positive access as the actual owner on a phone, still in sample mode.
2. In a representative isolated API/PostgreSQL instance, prove a freshly issued
   dashboard-only key can reach the two reports but no write or raw/device
   endpoints and that mixed scope fails. Revoke the fixture key afterwards.
3. Before any production use, validate actual API version, intended
   origin/issuer, known-good sampled report shape, timeout and error behavior,
   and real concurrency/capacity: resolve Agent Ops #68 benchmark/headroom on
   isolated PostgreSQL. Synthetic checks are not throughput evidence.
4. Only then explicitly approve and enable real data in the separate project.
   Roll back by reverting mode to synthetic and redeploying, then revoke the
   dedicated key. Recheck no older deployment aliases remain active with a
   credential; revocation is required because old builds may keep their config.

## Verification boundary

Risk **L3**: private aggregates and a server-side scope boundary. Run
`node verification/private-dashboard/vercel-live-check.mjs` from the repo
root. It uses the actual staged Web Handler with a never-networked synthetic
transport and exhausts a closed product of method/route/query/config/response
classes. The oracle is a table of admitted fixtures, literal ICT edges, fixed
request targets and redaction/no-fallback expectations. It does not generate
expected response fields from network inputs or the application.
It checks both paths and independently demonstrates reachable ready, no data
read, invalid config and upstream failure states. Seven targeted source mutants
must be rejected. Run `npm run test:dashboard` and `npm run build` as
regressions. This does not verify Vercel SSO configuration, live key issuance,
DNS resolution, real API transport, provider runtime packaging or database
throughput. Do not treat it as permission to activate live mode.

Candidate result (Node 24.24.0): 128,700 bounded states, seven targeted
mutations rejected, and build/dashboard regression commands passed. This is
offline evidence on the staged package, not authorization to use real data.
