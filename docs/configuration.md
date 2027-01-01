# Rules and skills

Catalog resolution is offline. Pass a trusted local checkout explicitly; manifests
cannot choose an API endpoint, credentials, executable or remote catalog source.

```powershell
uv run agentops init --slug my-project --profile backend-python
uv run agentops sync C:/Work/agent-ops --project C:/Work/my-project
uv run agentops sync C:/Work/agent-ops --project C:/Work/my-project --adopt --no-dry-run
uv run agentops config status --project C:/Work/my-project
```

The first command creates a manifest and refuses to overwrite one. For an existing
manifest, add `catalog: {profile: backend-python}` yourself. Available profiles are
`default`, `backend-python`, `backend-typescript`. Rules and skills merge in order
from defaults, profile, manifest; `exclude` removes an ID explicitly. The manifest
contract is `schemas/project-manifest.v1.schema.json`; unknown keys are rejected.

## Catalog profile reference

All profiles inherit the rules and skills in
[`config/defaults.yaml`](../config/defaults.yaml): rules `core/coding`,
`core/security`, `core/git`, `core/verification`; skills `implement-feature`,
`fix-bug`, `code-review`, `write-tests`. The table shows additions from each
profile before any manifest-level includes or exclusions.

| Profile | Additional rule ID (source path) | Additional skills |
| --- | --- | --- |
| [`default`](../catalog/profiles/default.yaml) | None | None |
| [`backend-python`](../catalog/profiles/backend-python.yaml) | `stacks/python` (`catalog/rules/stacks/python.md`) | None |
| [`backend-typescript`](../catalog/profiles/backend-typescript.yaml) | `stacks/typescript` (`catalog/rules/stacks/typescript.md`) | None |

Resolution remains **defaults → profile → manifest**; an explicit `exclude`
removes an ID. Profile names select distributed instructions only: they do not
run tools, choose a model, install dependencies or authorize a deployment.
See the [setup guide](../README.md) and
[native installation guide](native-installation.md) for those separate workflows.

Preview is the default. `--no-dry-run` applies; `--adopt` explicitly takes ownership
of preexisting output files/sections. Text outside the managed AGENTS.md markers
is preserved, including CRLF. Changed managed content causes a conflict. Removed
skills are deleted only when the prior lock proves ownership and unchanged content.
Symlinks, junctions, absolute output paths and path traversal are rejected.

Commit catalog changes before distribution. A dirty catalog is rejected unless
`--allow-dirty` is explicit; its content hash is recorded as unreproducible. Optional
`catalog.ref` must resolve to the checkout HEAD. Subsequent sync requires the locked
commit; check out that commit or use `--update` to approve a new revision. The tool
does not fetch/pull Git or execute catalog scripts. Local override files are not
supported; project selection is in the manifest.

Lock: `.agentops.lock.json`. Snapshots: `.agentops/snapshots/<revision-hash>.json`.
Commit the manifest, lock and snapshots when reproducibility across clones is wanted.
Snapshots contain the distributed instructions, never telemetry. Files are written
atomically one at a time, with ownership checks before writing and lock written
last. Before changing outputs, sync saves their previous contents in
a project-specific journal under the OS user data directory. A failed write restores
those contents. After
process termination, status reports `recovery_required`; rerun sync or rollback
with `--no-dry-run` to restore the interrupted update before applying the requested
revision. Recovery refuses to overwrite files edited since the interruption.
Keep the temporary recovery journal local; it can contain manual instructions.

```powershell
uv run agentops config rollback sha256:<64-hex-digits> --project C:/Work/my-project
uv run agentops config rollback sha256:<64-hex-digits> --project C:/Work/my-project --no-dry-run
```

Rollback verifies snapshot content hashes and current ownership. Capture reads the
bounded revision hash from the nearest registered project's lock. This identifies
distributed configuration, not proof that the agent read or invoked a skill.

Model policy labels in `config/model-policies.yaml` are preferences only. No model
selection or effort control is performed.

## Opt-in verified release package fetch

Distribution remains git-commit based by default. An explicit, opt-in command can
fetch a pinned release package and verify it into a new local directory for a
later offline `sync`:

```powershell
uv run agentops catalog fetch --release v<next-version> --sha256 <64-hex-digits> --output C:/Work/agent-ops-release
uv run agentops sync C:/Work/agent-ops-release --project C:/Work/my-project
uv run agentops sync C:/Work/agent-ops-release --project C:/Work/my-project --adopt --no-dry-run
```

Use the first release package produced with the current allowlist, which includes
`catalog/agents.yaml` and the generated Reviewer designations section. The
immutable historical `v0.1.0` package predates that allowlist; its actual
release artifact is **not verified** by this consumer (no immutable `v0.1.0`
bytes were downloaded or used). The offline historical-format receipt under
`verification/catalog-fetch/` builds a synthetic package from the `v0.1.0`
producer allowlist (no `catalog/agents.yaml`) and a rule without the generated
section, and exercises fetch plus offline `sync`; that is format-level evidence
only, not verification of the real `v0.1.0` artifact.

The operator must supply the exact release tag and the expected archive SHA-256
from a trusted pin. `latest`, moving tags, branches and arbitrary URLs are
rejected. The default release host is `https://github.com/altsun/agent-ops`;
`--base-url` exists for an explicit mirror and `--allow-loopback-http` is only
for offline loopback tests. Only HTTPS is accepted outside that explicit loopback
case. Redirects that leave the trusted host are rejected (GitHub's release asset
CDN hosts `objects.githubusercontent.com` and `release-assets.githubusercontent.com`
are accepted only when the release host is `github.com`). Responses are bounded
in size and time, and the command uses no token, credential, proxy environment
or telemetry; public release assets need no token. It downloads only the archive
and the `.manifest.json` sidecar, never the `.sha256` sidecar.

Verification happens before anything is extracted and fails closed:

- the archive SHA-256 equals the trusted `--sha256` pin (not merely the release
  `.sha256` sidecar, which only detects corruption and is not an independent
  signature);
- the manifest `schema_version` is the supported version; the manifest archive
  hash and size match the downloaded archive; the manifest binds package,
  `version` equal to the tag version, the exact tag, a full commit, repository,
  annotated tag object and the CI/provenance references recorded by the release
  build;
- each file's path, role, mode, size and SHA-256 match; only the allowlisted
  paths documented in [github-releases.md](github-releases.md) are accepted;
  required paths and role groups are present; extra or missing members,
  absolute paths, traversal, links, duplicates, non-deterministic tar metadata
  and unknown manifest schema versions are rejected;
- the inner `manifest.json` is byte-identical to the canonical manifest data
  bound to that archive.

A failed fetch exits nonzero with a specific reason code (for example
`archive_sha256_mismatch`, `unsupported_manifest_schema_version`,
`manifest_version_mismatch`, `manifest_tag_mismatch`, `manifest_commit_invalid`,
`allowlist_violation:<path>`, `unsafe_path:<path>`,
`archive_member_hash_mismatch:<path>`, `archive_duplicate_member`,
`untrusted_release_host`, `response_too_large`, `download_timeout`,
`output_exists`, `output_symlink_not_allowed`,
`output_parent_symlink_not_allowed`, `materialize_mode_failed:<path>` or
`materialize_mode_mismatch:<path>`) and leaves no output directory. Verified
files are written to a temporary directory beside `--output` and atomically
renamed; `--output` must not already exist. The destination path itself
(including a dangling symlink or junction) and its parent directory must not be
a symlink or junction.

Materialization and offline verification use an explicit platform mode
contract. On POSIX, each extracted file is chmod-ed to its recorded `0644` or
`0755` mode and the permission bits are read back during materialization;
`sync` re-verifies those exact bits (`release_mode_mismatch:<path>` on
mismatch). On Windows, NTFS has no POSIX permission bits: `os.chmod` only
toggles the read-only attribute, so materialization and `sync` require each
file to be writable, and the manifest/record mode value stays authoritative
metadata without an asserted executable bit. The `--output` destination and
the release source root are checked with the same no-symlink/junction policy as
other catalog paths (the source root itself as well as files inside it).

A successful fetch writes `.agentops-release.json` beside the extracted files.
It records the archive and manifest digests/sizes, `version`, `tag`, `commit`,
`tag_object`, `repository`, the CI/provenance references from the manifest and
the per-file list. When `sync` resolves a directory containing this record it
requires the record, re-verifies every extracted file and `manifest.json`
against it (rejecting tampering, extra/missing files, symlinks and junctions),
uses the recorded full commit as the catalog commit, and accepts `catalog.ref`
only when it equals that commit or the exact tag. A directory with a tampered or
incomplete record is rejected fail closed; deleting the record does not make the
directory syncable because it is not a Git checkout (an incomplete release-like
directory with `manifest.json` but no record fails with
`release_record_missing`). A normal Git checkout or worktree (a source with
`.git`) always keeps the existing Git resolution path, even when an incidental
`manifest.json` or `.agentops-release.json` file exists at its root; a release
source root that is itself a symlink or junction is rejected with
`release_source_symlink_not_allowed`. `sync` does not use the
network. The record is a local trust record like the lock and snapshots, not a
signature or attestation; signed tag/provenance verification beyond the
manifest's recorded references, automatic updates and CLI/wheel distribution
remain out of scope. `.agentops.yaml` still cannot choose a URL or remote source,
and git-checkout resolution, `sync`, status, rollback and capture behavior are
unchanged.

## Agent reviewer designations

`catalog/agents.yaml` is the catalog-owned registry of independent reviewer
models. Each agent is keyed by its stable public slug, the same slug used in the
`agent:<slug>` attribution. A `default.reviewer_model` covers agents that have no
entry. A model of `null` is an explicit fail-closed designation: the policy
requires the agent to stop and report the blocker instead of substituting a model
or self-reviewing. Adding an agent is one registry entry; the shared
`core/verification` rule does not list agent names or model IDs.

When `core/verification` is selected, resolution renders the validated registry
as a `## Reviewer designations` section of the managed `AGENTS.md`, so consumers
see the designations without needing this catalog checkout. The section is part
of the content hash, lock, snapshot and rollback. The registry is validated
strictly: unknown keys, invalid slugs, display names or model IDs, and missing
required fields are rejected. Older catalogs whose policy never referenced
designations still resolve; a catalog whose policy references the section but
omits the registry is rejected. Per-project overrides are not supported.

## Manual-only CodeRabbit verifier (opt-in prototype)

Four repositories adopted the same verifier at `verification/coderabbit/check_policy.py`
([vibe-cards #17](https://github.com/altsun/vibe-cards/pull/17),
[relationships #45](https://github.com/altsun/relationships/pull/45),
[cv-studio #14](https://github.com/altsun/cv-studio/pull/14),
[manga-reader #18](https://github.com/altsun/manga-reader/pull/18)). The initial
catalog copy has Git blob SHA `680cb39b5dd3b5124009fd4822257bdd91c8cc7e`
and raw SHA-256 `5375fba93c5dac77c6ac2107bed1c52e2442d454416ad082c1f9f14ca7ce7ad6`.

Only a project manifest may select this fixed file; profiles and defaults cannot:

```yaml
verification:
  coderabbit: true
```

Omission or `false` means no verifier selection. The source is
`catalog/verification/coderabbit/check_policy.py`; the destination is fixed. Sync
copies UTF-8 text with canonical LF (the catalog pins LF through `.gitattributes`).
There is no arbitrary path, executable, arguments, remote source or trigger in the
manifest. Sync, preview, status, recovery and rollback treat the script as data;
none executes or imports it. No workflow, GitHub permissions, CodeRabbit service,
`.coderabbit.yaml` or project-local verification documentation is modified.

```powershell
uv run agentops sync C:/Work/agent-ops --project C:/Work/my-project --update
uv run agentops sync C:/Work/agent-ops --project C:/Work/my-project --update --adopt --no-dry-run
uv run agentops config status --project C:/Work/my-project
```

Use `--update` when moving beyond the locked catalog commit and update a pinned
`catalog.ref` explicitly if present. Preview performs no writes; for an identical
existing verifier it reports that explicit adoption is required. Apply without
`--adopt` refuses an unowned existing verifier even if identical. A differing
unowned verifier is a conflict even with `--adopt`; review and reconcile it manually
before attempting adoption. If the consumer checkout uses CRLF, compare and
reconcile it explicitly rather than silently taking ownership. These restrictions
apply only to the verifier; existing rules/skills adoption behavior is unchanged.

The file participates in the existing config revision, managed-output content hash,
commit pin, snapshot and recovery journal. Status detects local edits or a missing
owned verifier; apply and rollback fail on drift. Opting out and applying removes
only an unchanged, previously managed copy, never an unowned local file. This
includes an explicitly adopted legacy copy. Rollback to an earlier snapshot uses
existing ownership checks; restoring a snapshot containing the verifier requires
current manifest opt-in. Re-enable it deliberately before restoring such a snapshot.
Older snapshots without this file remain valid. The snapshot and lock are local
trusted records, not signed attestations; do not edit them to bypass conflicts.
The existing per-file transaction/recovery model is retained, not a new process
mutex or protection against simultaneous editors ignoring the ownership checks.

Each repository retains its own manual-only `.coderabbit.yaml` policy. A human may
separately review the distributed script and choose whether to run it from the
project checkout. Distribution/status only prove file identity and ownership, not
policy correctness or hosted CodeRabbit behavior. No automatic review or execution
is introduced. The distribution tests read the catalog script as text only.

## Source code provenance

The existing default `core/git` rule includes provenance requirements. Review
the pinned update in preview before adopting it. Explicit exclusions still
apply. Sync distributes instructions only. The optional offline
[release checker](../verification/provenance/README.md) stays in agent-ops.
