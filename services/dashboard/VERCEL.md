# Agent Ops dashboard on Vercel (synthetic pilot)

This is a read-only, mobile-friendly **synthetic** pilot. There is no telemetry,
real project data, reporting API, authentication callback, database, or secret
configured in the application. The Cloudflare Worker retains its own identity,
audience and report access checks. Both entry points use the same HTML, CSS,
query policy and fixture generator.

## Deployment boundary

Use a separate Vercel project. Require **Vercel Authentication on All
Deployments** (not just preview), with the project accessible only to the owner.
Do not configure a bypass or public alias. Do not upload the rest of this
repository, link a database or add environment secrets. Deploy using
`services/dashboard/site` as the source root, with these files only:

- `api/dashboard.mjs` (standalone Node Web Handler / Fluid Compute)
- `view.mjs`, `window.mjs` (pure shared rendering/time/pagination)
- `vercel.json` (one same-origin rewrite from `/` to `/api/dashboard`)
- `public/robots.txt` (indexing directive, not authorization)

The handler accepts both incoming path forms so it works whether the platform
preserves the public URL or passes the rewritten function URL. None of the
files validates a Vercel or a Cloudflare identity: platform access protection is
a separate required gate, including on the function URL. Check anonymous
`GET /` and `GET /api/dashboard` are denied by Vercel, then check the actual
owner account can see the synthetic badge on both, including on mobile. Repeat
for any production alias separately. Missing private-access evidence is not a
pass. There is no switch to live mode.

## Source provenance

The original isolated upload was derived from Agent Ops main
`d6253f8e5094fccc64b66d2da3ecb2e5ecc3a19b` by extracting the renderer and
civil-window helpers without carrying any Worker API or authentication code.
The production source root for this pilot is always `services/dashboard/site`;
the pilot does not establish Git integration or the identity of a deployed
commit. Before uploading, build a SHA-256 receipt from that root, with no
secrets or local project metadata:

```sh
sha256sum api/dashboard.mjs view.mjs window.mjs vercel.json public/robots.txt
```

The initial staged preview source and PR candidate differ only by one final
blank line removed from each of `view.mjs` and `window.mjs`. Any deploy receipt
must use the actual uploaded bytes, not infer deployed integrity from the base
revision or from behavior parity.

## Verification

Risk **L3**, because the dashboard is intended to be private even though all the
pilot data is synthetic. From the repository root:

- `npm run test:dashboard` runs existing Worker verification and Vercel
  regression tests. Worker/adapter synthetic rendering parity includes
  independent page selections, errors and the full response-header set.
- `node verification/private-dashboard/vercel-check.mjs` loads only the five
  listed files from an isolated directory and exhaustively checks a bounded
  product of method, normalized route, group, month, usage page, cost page and
  invalid-field classes. The specification oracle classifies literal known
  values for ICT midnight rollover and the declared pagination ceiling; it
  does not derive expected results from the application. Every outcome
  (200/400/404/405) is witnessed. Mutation controls exercise method, route,
  filter, mode label, a new module import and forbidden network use. The closed
  module set and no-build/no-install config are checked against an allowlist;
  every bounded run forbids reading request headers/body and calls to fetch.
- `CHROMIUM_PATH=/usr/bin/chromium python3 verification/private-dashboard/vercel-browser.py`
  validates the rewritten route with a loopback-only Web Handler bridge and
  Playwright at 390 and 1280 px: filters, page links/hash anchors, other-page
  preservation, no overflow or off-origin request.

Candidate result (Node 24.24.0): dashboard suite **PASS**; 98,000 Vercel
states (512/9,288/14,700/73,500 for HTTP 200/400/404/405), six rejected controls
and three passing focused regression tests. Existing Cloudflare Worker and API
policy cases also passed. Chromium **NOT RUN** in that sandbox because the
system browser binary was absent and the official package download was blocked.

The model covers listed input classes, not all JS programs. Source capability
checking is a maintenance guard, not proof over arbitrary JavaScript. The test
bridge is not a Vercel router emulator. Hosted bundling, native mobile Safari,
Vercel authentication, allocation limits and real telemetry are outside local
verification; confirm provider-side access and routes before any broader use.
