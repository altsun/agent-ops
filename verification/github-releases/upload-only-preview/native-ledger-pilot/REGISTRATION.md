# Separable default-false source registration variant
This local candidate combines corrected V8 synthetic-only visibility correction
and one exact registered workflow source file
.github/workflows/release-ledger-cas-pilot.yml (only the first comment
differs from the previously reviewed V8 activation.workflow.yml.disabled).
No actual registration, enabled variable, dispatch, environment,
rules/ref creation or release action was done. It is provisional on
#252 exact signed HEAD; rebind after actual main acceptance, rerun exact
proof and independent L4 review, ask owner explicit combined source PR
approval. Keep source-only variant separate if owner chooses no
registration.

At this time actual AGENT_OPS_LEDGER_PILOT_ENABLED value/absence cannot
be verified via connector; owner must independently verify absent or
false before publishing registration. If already true/unknown, HOLD
registration (do not silently change it). Actual source uses only
workflow_dispatch, both jobs use case-insensitive Actions expression equality to variable true and a first-step shell requiring exact lowercase before any checkout or provider action, own public
repo ID/name, main ref and attempt1; no push/tag/schedule/workflow_call
or release trigger. Default absent is not a guarantee of existing
repository value. One ordinary source PR CI only, no pilot job runs
until separately owner-approved enable and dispatch. No main/tag/
release publisher or existing workflow edits. CLI independently requires
exact native hosted context/owner setup/artifact/approval, scope fixed
synthetic ref. All setup and real test approvals remain separate as in
V7-VISIBILITY.md and CURRENT-BASE.md. No package or additional credential
for this source.

check-registration.py compares exact active candidate bytes against the
reviewed disabled projection (header only), runs existing actual YAML
scope verifier, parses only its literal conjunction with independent
finite truth-table oracle and checks omission mutants. Not proof of
GitHub scheduler/permission, actual variable, owner/runner setup or
native hosted CAS. No real workflow invocation. The actual registered
file remains local in this candidate; no remote action or activation.

V8 proof: the previously reported one scheduled world was incorrect. Official GitHub Actions string comparisons ignore case (https://docs.github.com/en/actions/reference/workflows-and-actions/expressions#operators). Bounded literal case-insensitive scheduling model: 128 worlds, two scheduled (true and TRUE), FP/FN0. The actual first-step shell and existing CLI independently refuse uppercase before checkout/provider transport; only literal lowercase true passes these guards. Actual local proof: 14 shell controls (Git Bash/WSL Bash), one schedule-model regression mutant, seven registration projection mutants; all four normal/-O Windows/WSL commands EXIT0. No claim of actual hosted scheduling or authority. V8 source-only patch's 16 offline commands preserved. Actual repository activation
variable, native settings, runner and host workflow NOT VERIFIED or run.
Before publication, separately verify current main and real flag absent/
false; no hidden change to flag or source trigger.
