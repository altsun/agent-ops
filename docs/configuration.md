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
