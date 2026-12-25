# CI PostgreSQL dynamic service port (L3)

## Defect and scoped change

The API database job failed before checkout when its hardcoded host TCP port 55432 was occupied: [Agent Ops #142 run 51831391906, job 160240801829](https://github.com/altsun/agent-ops/actions/runs/51831391906/job/160240801829), step Initialize containers, Docker bind address already in use. The earlier build-toolchain receipt records the same runner failure. A CI rerun is not a durable fix.

Stacked on #139 exact `3a26a29ac3bde09f2fa537417e0499c691eb30a1`. GitHub [service-container syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idservicesservice_idports) permits automatic free host-port assignment; [job context](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#job-context) exposes assigned ports. The job requests container TCP 5432 without a host port, reads the string-keyed service port into a step environment, validates canonical decimal 1–65535 in Bash, and appends the same loopback synthetic DATABASE_URL using the runner's [GITHUB_ENV file](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands#setting-an-environment-variable). No static fallback, expression interpolation into shell code, public credential disclosure beyond existing synthetic test configuration, skipped acceptance check, deploy, or production access. Existing local Compose mapping remains unchanged; existing PostgreSQL image pin and other workflow steps unchanged.

## Verification

Candidate workflow SHA-256 `835e3f930f525a6ce9db471f57fb0dc27ed49a656ad52994e7a82387a09417d8`, pinned parent workflow SHA `c12a5f9cebde452ba93534c1695dcddbcee8fdb325946700096bb66d723db18a`. Independent YAML semantic diff oracle validates only the dynamic mapping, old static URL removal, first binding step and exact unchanged remainder. Enumerate 32 structural worlds (one correct, 31 incorrect); real Bash 56 bounded cases (14 accepts, 42 refusals, existing env file content preserved), four targeted shell mutants rejected, no assertion removal under Python -O. Source of current job is parsed and compared to the historical Git object rather than trusting a check label. The previous #139 change-specific proof is replayed against #139's exact historical CI workflow and current unchanged Compose; this successor verifier binds the actual CI workflow and preserves the image/OCI data by equality. Actionlint 1.7.12 validates the final string key for the GitHub job context.

```sh
python verification/postgres-ci-port/check.py /bin/bash
python -O verification/postgres-ci-port/check.py /bin/bash
python verification/postgres-image-pin/check.py
python -O verification/postgres-image-pin/check.py
python verification/postgres-image-pin/baseline-replay.py
```

Native Windows uses the installed Git Bash executable instead of /bin/bash; isolated Linux Python 3.12.16 uses /bin/bash. Both normal/-O and the previous historical verification pass. Actual optional native witness (`python verification/postgres-ci-port/native-docker-witness.py`, requires Windows/WSL Docker and the already present exact amd64 image config ID) created two disposable PostgreSQL 17.12 databases on a dedicated bridge, requested loopback-only automatic host mappings 63765 and 63766, independently observed both distinct assigned ports and Windows loopback TCP reachability, plus successful SQL inside each container. No real data or production, no external calls; this local bridge witness is not OS network-none. The final witness now refuses unreachable TCP or failed cleanup and emits the result only after cleanup; exact disposable containers/bridge removed. Actual hosted fixed-port failure is the negative witness; a separate local attempt was not accepted as a fixed-collision proof. The first internal-network rehearsal did not publish ports and was not used as a positive witness.

Limits: finite input/shape model, not proof of arbitrary GitHub runner timing or port availability. Local TCP reachability is not authenticated SQL over the mapped host port; the actual CI job exercises database migrations/tests over the assigned mapping. Existing scanner/gate acceptance remains independent.
