"""Inactive V11 prepare-only diagnostic: no native defaults, writer or approval.
Uses exact retained V10 gates and native read adapter. Only inert factory tests
are allowed until a separately reviewed workflow/source binding is available.
"""
import json
import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bridge as b
from check import sha
import expiring_native_entry as native
import expiring_preview as v
import hosted_cli as h

# Public closed enums. No provider string, error body, header, exception text,
# token, URL, path argument, OID, timing or arbitrary request value is emitted.
STAGES = frozenset({
    "context", "setup", "receipt", "clock", "runner-root", "token",
    "reader-construction", "live-fence-before", "prepare-snapshot",
    "live-fence-after", "manifest-local-write", "unknown",
})
ROUTES = frozenset({
    "repo", "run", "jobs", "environment", "environment_branches",
    "rules", "ruleset", "ref", "workflow_source", "commit", "tree",
    "blob", "signature", "main_ref", "none",
})
# Each known internal fixed gate string is mapped only under its originating
# stage. Transport failures always receive a separate route, never a raw
# provider error or even an unrecognized exception argument.
GATES = {
    "context": frozenset({"pre-checkout-denied", "preflight-agreement",
                         "owner-hosted-context", "job-context", "setup-input-cap",
                         "setup-bytes-cap", "setup-canonical", "setup-shape",
                         "setup-binding", "operator-shape", "operator-binding",
                         "operator-unverified", "envelope-cap", "envelope-bytes",
                         "envelope-version", "numeric-context"}),
    "setup": frozenset({"exact-synthetic-scope", "exact-reviewed-workflow-bytes"}),
    "receipt": frozenset({"preflight-receipt-cap", "preflight-receipt-binding"}),
    "clock": frozenset({"invocation-window", "invocation-clock"}),
    "runner-root": frozenset({"runner-temp"}),
    "reader-construction": frozenset({"token-shape", "read-run", "setup-shape",
                                      "setup-binding"}),
    "live-fence-before": frozenset({"native-run-fence", "native-main-fence"}),
    "live-fence-after": frozenset({"native-run-fence", "native-main-fence"}),
    "prepare-snapshot": frozenset({
        "setup-shape", "setup-binding", "job-context", "prepare-time",
        "repo-identity", "run-identity", "jobs-bound", "prepare-job",
        "active-rules", "ruleset-observable", "ruleset-public-drift",
        "rules-owner-expected", "ruleset-bypass-present", "ruleset-bypass-hidden",
        "environment-admin-bypass", "environment-admin-bypass-hidden",
        "environment-timestamp", "environment-policy", "environment-rules",
        "owner-reviewer", "environment-branch", "environment-drift",
        "ref-identity", "genesis-head", "genesis-identity", "signature-query",
        "signature-binding", "signed-source-genesis", "tree-identity",
        "tree-bound", "tree-dir", "tree-file", "tree-paths", "genesis-blob",
        "blob-shape", "blob-size", "genesis-marker", "workflow-path",
        "workflow-source",
    }),
    "manifest-local-write": frozenset({"manifest-path"}),
}

class Diagnostic:
    def __init__(self):
        self.stage = "unknown"
        self.route = "none"
        self.read_failure = False

    def enter(self, stage):
        self.stage = stage if stage in STAGES else "unknown"
        self.route = "none"
        self.read_failure = False

    def held(self, error=None):
        reason = "unknown"
        if self.read_failure:
            reason = "provider-read-unverified"
        elif type(error) is ValueError and len(error.args) == 1:
            # A hostile exception cannot emit arbitrary chars: only a fixed
            # exact allowlisted literal selected from the stage's own table.
            value = error.args[0]
            if type(value) is str and value in GATES.get(self.stage, ()):
                reason = value
        return {"result":"HOLD","write_authority":False,
                "stage":self.stage,"route":self.route,"reason":reason}

class ReadObserver:
    """Observe only typed fixed route identity, preserving native reader."""
    def __init__(self, reader, diagnostic):
        self.reader = reader
        self.diagnostic = diagnostic

    def get(self, key, value=None):
        d = self.diagnostic
        d.route = key if type(key) is str and key in ROUTES else "none"
        d.read_failure = False
        try:
            return self.reader.get(key, value)
        except Exception:
            d.read_failure = True
            raise

def execute(env, *, read_connection, clock=None):
    """Exact read-only V10 prepare prefix with closed diagnostics.
    No actual default connection; no receipt or pilot phase, writer factory,
    environment approval, mutation or persistent grants.
    """
    clock = (lambda:time.time_ns()//1_000_000_000) if clock is None else clock
    d = Diagnostic()
    if not callable(read_connection):
        return d.held()
    outer = h.InvocationClock(clock)
    try:
        d.enter("context")
        bound = native.BoundEnvironment(env)
        d.enter("clock")
        now = outer.tick()
        d.enter("context")
        s, o, c, actual = v.preflight("prepare", bound, now)
        d.enter("clock")
        outer.arm(s)
        d.enter("setup")
        native.exact_setup(s)
        d.enter("receipt")
        v.retained_preflight(bound, actual, s)
        d.enter("clock")
        outer.tick()
        # Preserve original nested invocation clock and repeated preflight.
        temporal = h.InvocationClock(outer.tick)
        d.enter("clock")
        now = temporal.tick()
        d.enter("context")
        s, o, c, actual = v.preflight("prepare", bound, now)
        d.enter("clock")
        temporal.arm(s)
        d.enter("receipt")
        v.retained_preflight(bound, actual, s)
        d.enter("clock")
        temporal.tick()
        d.enter("runner-root")
        root = h.safe_root(bound)
        d.enter("token")
        token = bound["GITHUB_TOKEN"]
        d.enter("reader-construction")
        native.exact_setup(s)
        reader = ReadObserver(native.NativeV10ReadOnlyHTTP(
            token,s,c["run_id"],connection_factory=read_connection),d)
        d.enter("live-fence-before")
        v.exact_live_fence(reader,s,c)
        d.enter("clock")
        observed = temporal.tick()
        d.enter("prepare-snapshot")
        raw = b.prepare_manifest(reader,s,c,observed)
        d.enter("live-fence-after")
        v.exact_live_fence(reader,s,c)
        d.enter("clock")
        temporal.tick()
        d.enter("manifest-local-write")
        with h.direct_manifest(root).open("xb") as f:
            f.write(raw)
        return {"result":"PREPARED_READ_ONLY","write_authority":False,
                "manifest_sha256":sha(raw)}
    except Exception as error:
        return d.held(error)

def main():
    # Standalone invocation has deliberately no real transport.
    print(json.dumps(Diagnostic().held(),sort_keys=True))
    return 2

if __name__ == "__main__":
    sys.exit(main())
