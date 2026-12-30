# Grok compatibility preview (L3, offline synthetic only)

## Scope and acceptance

The existing catalog renderer `src/agentops/catalog.py` emits a managed
AGENTS.md section and .agents/skills copies. It does not distribute Cursor
legacy .cursorrules or .cursor/rules output. Do not replace or reinterpret
those files, change manifest defaults, install Grok or trust symlinks/junctions.
This disconnected prototype reads one explicitly synthetic JSON fixture on
stdin; it neither discovers real filesystem entries nor runs vendor commands,
hooks, scripts, MCP, network requests or configuration. It cannot authorize
distribution, activation, a change of ownership, or rollback. Existing
`distribute`, `config_status`, rollback and recovery journals are unchanged.

Official public sources checked 2026-12-30:
- [Terminal UI project rules](https://docs.grok.com/build/features/project-rules)
- [Agents Window project rules](https://docs.grok.com/build/agents-window/rules)
- [CLI reference](https://docs.grok.com/build/cli/reference)
- [Build changelog](https://grok.com/product/build/changelog)

The historical Cursor documentation route redirected to the Grok Agents Window
page at review time. Do not infer historical .cursorrules, nested Cursor MDC
or runtime parity from that redirect. Cursor legacy classification is UNKNOWN.
The 2.0.5 release notes describe integration with Cursor's agent harness;
2.0.31 documents temporary model-capacity retry and skill link/filter fixes.
Neither permits changing existing Agent Ops copy-only policy. The 2.0.31 notes are not version-specific proof of the
documented discovery semantics. Actual desktop version and legacy execution
remain UNKNOWN; this matrix is documentation-derived, not a vendor contract
or version-specific binary behavior.

| Fixture relative to the applicable project root/current ancestor | Terminal UI (discovery / activation) | Agents Window (discovery / activation) |
|---|---|---|
| AGENTS.md (root through cwd), documented aliases | FULL / ALWAYS | UNKNOWN scope parity |
| direct .grok/rules/*.md | FULL / ALWAYS | UNKNOWN |
| direct .cursor/rules/*.md or .claude/rules/*.md | FULL / ALWAYS, frontmatter stripped | .cursor MD ignored; .claude unknown |
| direct .cursor/rules MDC, alwaysApply true | FULL / ALWAYS | RULE / ALWAYS |
| direct MDC valid glob or description | POINTER / UNKNOWN | RULE / file-match or relevance |
| direct MDC valid empty selectors | NOT_DISCOVERED / NONE | RULE / manual |
| nested .cursor/rules MDC | NOT_DISCOVERED / NONE | RULE / applicable valid metadata |
| ignored entries | NOT_DISCOVERED / NONE | UNKNOWN unless plainly unsupported format |
| unrecognized, absent/malformed MDC metadata | conservative UNKNOWN where applicable | conservative UNKNOWN |

Terminal UI global precedence and current directory ancestors are documented,
but global/user/team rules are intentionally excluded; no claim of overall
priority, conflict resolution, tokenization or prompt adherence. Pointer
discovery is not equivalent to an automatically attached scoped rule.
The classifier labels compatibility metadata stripping and possible duplicate
content; a duplicate digest is not proof that the vendor loads duplicate text.
Safe relative path IDs are hashes and are not anonymization for real projects.
Never feed raw runtime output, user paths, prompt text, credentials,
endpoint/configuration files or personal data to this prototype. All input is
synthetic. A reported ignored/link fact is an externally supplied fixture
assertion, not evidence of actual filesystem integrity.

## Synthetic wire format and invariants

See `scripts/preview-grok-rules.py` and `check.py`. Versioned fixture schema
agentops-grok-synthetic-v1 is **ours**, not the undocumented vendor JSON schema.
Records contain only relative synthetic path, explicit ignored/link booleans,
body digest and presence/boolean frontmatter flags. Scope is an explicitly
synthetic cwd. Reject unknown fields, duplicate JSON keys, duplicate/case
collision paths, absolute/parent/backslash/drive/device names, path and input
bounds, links/junctions, invalid flags/version/evidence, and mismatched expected
vs observed catalog binding. Do not normalize unsafe paths into valid paths. V2 rejects impossible file/directory
prefixes and inconsistent ASCII case spelling at every shared ancestor, including
cwd directory prefixes. Exact shared directories with distinct file leaves remain
valid. Rule inventory + cwd and catalog snapshot managed-file inventory are
separate logical roots; never infer POSIX/Windows case parity from conflicting
fixture spellings. The helper validates the snapshot tree after exact lock and
revision checks; a consistently rebuilt digest cannot authenticate an impossible
tree.

The fixture helper derives expected/observed binding using the catalog's
canonical JSON fingerprint formula and checks the existing revision formula,
managed output content hashes, full catalog commit and renderer, lock/snapshot
agreement, and explicit synthetic manifest catalog pin and profile. It does
not parse arbitrary YAML, scan project files, verify signatures/ownership or
authenticate caller-supplied hashes. Actual catalog trust remains external;
receipt states binding_authenticated=false. A changed config/rollback
revision requires a fresh independent observation, never automatic restore,
overwrite, adoption or equivalence. Unknown histories and failed verification
cannot become PASS. The adapter writes nothing; receipt binds all normalized
outputs, input binding and cwd IDs using canonical ordering.

Formalizable bounded invariant: every accepted fixture belongs to the exact
version/schema/binding and bounded path domain, every rule receives no more
than its documented surface-specific classification, and a receipt contains
no raw path/contents or state-changing command. Independent literal table
specifies allowed discovery and activation for representative paths and
selectors, crossed with ignored state; compare actual implementation to
known-answer rows rather than reproducing its branches. Positive fixtures,
negative reason witnesses, actual source mutations and CLI execution provide
non-vacuity. Exhaustive within the listed finite domain, not proof for
arbitrary YAML/globs/filesystem states; no parser for vendor output or real
globs. No new dependencies.

Native Windows Python 3.12.0 and WSL Python 3.10.12 normal/optimized
checkers all exit 0: 34 literal surface worlds plus 16 order-sensitive topology
worlds; FP/FN 0, 38 invalid controls, 9 killed actual source mutants, 0 survivors,
1 positive and 1 negative actual CLI invocation each. V2 specifically closes
five independently observed V1 topology errors: file-as-parent, case alias at
shared ancestor, cwd ancestor file, cwd case ambiguity, and re-bound snapshot
case collision. Exact base 2651b5e5a634947c759a4534d78b4f9a7813f5cb; no overlap
with open #156 or #187-190. See evidence.json. Full vendor and hosted CI NOT RUN.

Run:
```text
python -B verification/grok-rule-compat/check.py
python -O -B verification/grok-rule-compat/check.py
```

The checker executes the actual stdin entry point for valid/invalid fixtures.
It does not execute Grok. The official inspect command concerns discovery,
not activation or adherence, and no stable vendor JSON shape is asserted.
Native visibility of a Grok executable was checked without running it;
actual vendor discovery, Desktop/cross-OS behavior, rendering and real user
paths NOT RUN. No production access, network API, hook/MCP execution, global
install, CI trigger, rollout or distribution mutation.
