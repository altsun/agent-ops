# V6 inactive pilot: exact current-base dossier (2027-01-01)
Risk **L4** (future supply-chain mutation authority and concurrency); this
PR adds inactive source and offline proof only. No active workflow, settings,
ref/environment creation, release, asset upload, tag, credential access or
deployment. No production/live provider proof or security/billing clearance.
All fourteen previously reviewed V6 files are byte-identical. Their older
date/SHA references are historical preparation receipts, not claims of current
main. This separate dossier records the current source and authorization
boundaries. No implication that the future activation is approved.

## Base and scope
Current Agent Ops main at preparation:
33981704bb643553f0c9f548db86fcae4bd150d3, tree
4d1a4e89c1026acc79dad82da7a504a1fbaa6c3f, signed ordinary merge of #251.
#251 contains nine inactive upload-only and native-ledger feasibility files
under the parent directory; no existing native-ledger-pilot paths. Current
candidate adds only this subdirectory, no modification of any shared rule,
publisher, release gate, active workflow, canonical verification command or
existing receipt. Re-read AGENTS.md, catalog/rules/core/git.md and
verification.md. Exact base no-force/signing/attribution/independent-review
gates still apply. Future direct metadata append is deliberately synthetic-only
and must separately be approved under an exact dedicated rule; no PR or
signature protection bypass for main or another ref.

Current read-only source inventory shows checks workflow ci.yml active
(ID 410977185), triggers PR/main push/all tags; release workflow tag push
only; OSV npm main path push + dispatch, PyPI main path push only; Dashboard
PR-only, contributor/ScanCode workflow_call only. No registered
release-ledger-cas-pilot.yml. Candidate files end in .disabled outside
.github/workflows; even projected activation requires absent-by-default
AGENT_OPS_LEDGER_PILOT_ENABLED exactly true. Existing automatic CI/CD
or third-party integration state must be re-read immediately before any
separately approved future source registration or launch; existing workflow
triggers are not an exhaustive assertion about external integrations.

## Actual current settings/read-only evidence
Public repo GET verified altsun/agent-ops ID 1450053763, active non-fork,
default main. GitHub ruleset GET returned active:
- 30858311 exact refs/tags/v0.1.0 update/deletion protected, zero bypass.
- 30976176 exact refs/heads/main PR/deletion/nonfastforward protected,
  zero bypass.
No synthetic ref matches these exact rules. Proposed
refs/heads/mana-release-ledger-cas-pilot-20261231-01 returned Branch not
found 404. No ref creation or mutation. Repository environment-list
read through connector is unsupported (400); do not infer absence from it
or try an alternative credential. Current exact synthetic-only environment,
required reviewers and no-admin-bypass UI proof remain NOT VERIFIED.
Operator independently verified owner UI receipt and explicit empty
ruleset bypass actor readback are mandatory before setup; no broad rights.
Owner/signer numeric identities in fixtures are synthetic except verified
public repository ID. No current operator or signer authority inferred.

Current base post-main checks run 53070302287 observed in_progress
at preparation; Ubuntu standard client 164335977329 success,
API database and node-windows success, Windows client pending,
OSV fixture skipped. Existing GitHub standard hosted ubuntu-latest is
used in the public repo; official
[Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage)
documents free standard GitHub-hosted runner usage in public repos. The
proposed native test needs two standard ubuntu-latest jobs each capped
5min, one direct <=8192-byte manifest artifact with 1-day retention,
and no package acquisition/paid API or larger runner. Actual remaining
account artifact/storage/runner capacity and API-rate budget are not
exposed by current verified read-only evidence; do not claim account
balance. Before separate launch verify no incremental cost/available
quota and exact native rate headers; lack of evidence/denial HOLD.
Existing public runner success is not a future reservation.

## Owner approval packet (separate gates, no activation here)
1. After #251 post-main acceptance, publish this exact inactive source
   under ordinary signed PR/free CI and exact independent reviewer gates.
   Registration of a future workflow is outside this source-only PR.
   No auto-deploy or release/version bump.
2. Separately choose one new synthetic-only branch/environment setup:
   approved signed orphan genesis marker (one synthetic file), exact
   protected branch rule signed/linear/no delete/nonfastforward, no
   bypass, no relaxation of current main/tag/inherited rules. New
   release-ledger-cas-pilot-20261231-01 environment sole owner reviewer,
   branch policy main. Either already-authorized distinct initiator
   with prevent-self-review=true, or explicitly owner-approved sole
   owner dispatch and separate owner review with prevent-self-review=false
   only for this new synthetic environment. Not independent two-person
   approval. Actual UI no-administrator-bypass proof and rule detail
   explicit bypass=[] independently verified; missing provider visibility
   stays HOLD rather than broadening permissions.
3. Separately approve registering exact reviewed workflow at signed main
   source SHA (no push trigger, default activation false). Re-read
   actual settings/identity/permissions and check artifact/rate/budget.
   Owner setup envelope freezes exact repo/ref/genesis/tree/marker/
   rules/environment/owner/source workflow SHA and byte SHA/rule IDs,
   operator reviewed UI proof digest, <=15min issuance/expiry and explicit
   synthetic residual-risk acceptance. No credentials in manifest.
4. Separately approve enabling only this exact synthetic run and one free
   workflow_dispatch attempt1, no rerun, no other writes. Read-only
   prepare only canonical manifest artifact; owner reviews exact
   digest comment in new environment. Final pilot verifies exact actual
   job/approval, signed source/genesis/parent, current rule/claim/monotonic
   time and exact artifact. At most two fixed createCommitOnBranch
   expectedHeadOid requests to the synthetic ref. Discover actual native
   signer/error, no fake pre-known signer/error. Unknown mismatch cause,
   unsigned/unknown signer, denial, partial or ambiguous result HOLD,
   no second batch/retry. Preserve exact signed winner and bounded
   receipts only. Local marker is same-runner, not global durable CAS.
5. Separately approve deactivate exact flag after one bounded run, retain
   protected evidence ref by default or separate exact cleanup after
   proof. Real release ledger and real owner-approved draft upload-only
   remain independent gates. Actual release path must be verified before
   either repository version bump. No live provider call authorized here.

## Verification scope
Exact V6 source copies reuse their own pure independent oracle, actual
inert native/read/write transport, positive and reason-specific negative
controls, temporal regressions/mutations, and literal disabled workflow
projection checks. No runtime imports from base's changed release_gate.py,
verification/github-releases/check.py or actual publisher; no visible UI
change. Exact current base integration still replays self-contained
offline checks on Windows and WSL normal/-O; native hosted test,
privileged settings and actual credential authorization explicitly NOT RUN.

Actual exact current-base replay: from this subdirectory, run each of
check.py, check-native.py, check-bridge.py, check-hosted.py with
python -I -B and python -I -B -O. Windows native Python3.12 and WSL
Ubuntu-22.04 Python3.10 all sixteen commands EXIT0. Pure 32 worlds/1
admit, FP/FN0,35 controls,7+8 mutants; native41 controls/5 mutants;
bridge16 worlds/1 admit FP/FN0,26 controls/5+8 mutants and25 temporal
controls/5 mutants; hosted24 controls/6 CLI+8 workflow mutants. Prior
clock150->123 regression zero marker/writes; actual inert explicit TLS
no keylog, no hidden replay. Exact fourteen source hashes unchanged;
only this base dossier was added after replay. Actual hosted native
API, credentials, settings, workflows/activation, release/asset writes
NOT RUN. No actual CAS/authority claim. Cached diff check and worktree
readback clean.
