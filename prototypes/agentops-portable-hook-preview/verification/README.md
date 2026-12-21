# Bounded portable hook verification

## Contract and independent oracle

For the finite Cartesian product in `check.py`, the hook emits exactly a fixed
receipt if and only if the envelope represents a SessionStart event, a nonempty
string ID, and a lexical absolute working directory in the supported test
dialects. The expected outcomes use pre-labelled input representatives, not
the implementation's regex or path library. Input shapes, OS paths, and unknown
fields vary independently. Each successful receipt is validated by the upstream
output schema and checked byte-for-byte. The upstream input schema validates
synthetic spec envelopes, independently of the implementation. Unknown input
keys are tolerated by the hook per the spec's handler rule but are outside the
producer schema.

An explicit witness count requires both accepting and rejecting cases. Targeted
source mutants test non-vacuity. Byte-limit boundaries and invalid UTF-8 and
malformed JSON are separate from the Cartesian product. This is a bounded model,
not a proof of all JSON, OS path semantics, or client configuration behavior.

## Offline replay

Obtain [plugin.schema.json](https://github.com/agentplugins/agent-plugins-spec/blob/3d00b03add3144cf21697ece5b233cb2af41d886/schemas/1.1.0/plugin.schema.json)
and [hooks.schema.json](https://github.com/agentplugins/agent-plugins-spec/blob/3d00b03add3144cf21697ece5b233cb2af41d886/schemas/1.1.0/hooks.schema.json)
as original raw bytes from the immutable Agent Plugins v1.1.0 upstream commit.
Place them outside the repo, e.g. in `SCHEMA_DIR`; the verifier pins both byte
digests and uses no network. Requires Node and Python 3 with jsonschema. From the
repository root:

```sh
python3 prototypes/agentops-portable-hook-preview/verification/check.py "$SCHEMA_DIR"
```

The test runs the declared Node process directly with the plugin directory as its
working directory and carries the identical portable fixture contract for Codex and
Copilot CLI. It does not use either client's loader. Actual plugin installation,
trust prompts, dispatch, shell avoidance by a given client, and native Codex /
Copilot CLI / other-client execution are **NOT RUN**. Upstream norm:
[Agent Plugins 1.1 §7.3](https://agent-plugins.org/specification#73-hooks).
Copilot CLI manifest support:
[GitHub Copilot plugin reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference).

## Receipt (Linux)

Agent Ops base: `52df984df810edd246d29111399494ce147d89ac`. Node 24.24.0;
Python 3.12.16; jsonschema 4.26.0. **PASS**: 675 model cases (24 emit / 651 no-op),
9 separate byte/shape controls, 5/5 targeted mutants rejected and 2 rejected schema
controls. **NOT RUN**: native client acceptance (including native Windows and
client event dispatch). Windows path spellings are synthetic. No global hooks,
provider calls, installations, or remote writes were performed.

For separately approved native acceptance, start a new trusted root session in a
throwaway project on each documented compatible client version. Capture whether
the exact fixed marker is emitted once, then verify no marker on resume and
subagent sessions and no activity before trust. Record each binary/surface and
its trust decision. Do not reuse a user's real events, chat history, or telemetry
to run that check.
