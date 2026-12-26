# PostgreSQL local/CI service image pin (L3)

The two test-only PostgreSQL service declarations previously used the same
mutable and obsolete minor tag, `postgres:17.4`. PostgreSQL's
[versioning policy](https://www.postgresql.org/support/versioning/) lists
17.12 as the current supported 17.x minor on 25 December 2026; the
[17.12 release notes](https://www.postgresql.org/docs/release/17.12/) document
security and correctness fixes. Keeping the major version and Bookworm base
reduces compatibility changes. This changes only the local development/test
Compose service and the CI database service, not production Neon or deployments.
Existing named volumes are not started or migrated by this patch.

New reference: `postgres:17.12-bookworm@sha256:b05ed042e6779f57c6a9b67eb475035c254a7ac8b6dfb1280491aa5bd83da3b8`.

## OCI provenance and runtime witness

- [Docker Official Image](https://hub.docker.com/_/postgres), immutable
  [Dockerfile source](https://github.com/docker-library/postgres/blob/5f4fd2610c1a678ef1bc7ec2962e39f32d895387/17/bookworm/Dockerfile).
- Raw 6,496-byte OCI index from Docker Registry, stored as `index.json` and
  SHA-256 verified against its immutable index digest. Independent official
  Docker Hub tag API returned the same index digest. Linux amd64 child
  c971265bf9c7e0a53d124a8d1d08ec8ced4d51476eba8ae119301a925f8b83f5;
  Linux arm64/v8 descriptor b8c48310284a3933076303c9dec9aaab124e08ffd58d974a6241487a8860f23f.
  Registry checksum and declared source are not signed build provenance.
- Actual local Docker pull by index digest, platform linux/amd64, succeeded.
  Image config ID `sha256:41bd62b1c39c6fc5d2d7d29f684f5a0039f7ffecd215e31a92a807494c201b09`.
  Disposable network-none initialized database `agentops_test` returned
  PostgreSQL 17.12 (Debian 17.12-1.pgdg12+1), readiness exit 0 and transaction
  rollback count 0. No persisted/host-bound volume or host port. The first
  smoke's multi-statement fixture rolled its table creation back; corrected
  fixture creates table separately, then tests rollback. Both attempts used
  disposable containers and stopped them. No production access.

## Formal evidence

Base is exact #132 HEAD `18268a05b489dc9f58d97c24ce047ea369fd4a9d`; this is stacked
on the pinned-toolchain/workflow changes to avoid overwriting concurrent work.
The invariant is identical immutable image references in both services, same
non-image YAML semantics (including env, ports, volumes, other workflow jobs),
and exact OCI index bytes with amd64 and arm64 descriptors. PyYAML BaseLoader
preserves scalar text, custom mapping loader refuses duplicate keys. Baseline
replay independently derives semantic hashes from the pinned Git object. No
formatted YAML rewrite is needed; only two image references change.

Independent Cartesian oracle: 2^5 combinations of matching Compose/CI pins,
matching non-image semantics for each, and exact index. Exactly one accepts.
Native Windows Python 3.12.0 and isolated Linux Python 3.12.16 normal/-O:
32 worlds, 1 positive and 31 negatives, zero mismatches. Four verifier mutants
rejected (Compose pin, CI pin, normalized configuration, index digest). Three
additional controls reject an obsolete minor label, a platform-specific child
digest substituted for the index, and duplicate YAML keys.

```sh
python verification/postgres-image-pin/check.py
python -O verification/postgres-image-pin/check.py
python verification/postgres-image-pin/baseline-replay.py
```

Baseline replay requires the pinned base commit in the local Git object graph.
The verifier is deliberately a change-specific receipt, not a policy forbidding
future intentional changes to Compose/CI. Upgrade and revalidate future minor
releases rather than blindly updating the digest. AMD64 smoke is not arm64
native acceptance. No claim of complete OS vulnerability clearance, publisher
attestation, production deployment or repository-wide security-gate PASS.

The later CI dynamic-port migration preserves this original pin proof by replaying
the CI workflow from exact #139 Git object and checking current Compose.
Current CI semantics and preserved image pin are independently checked in
verification/postgres-ci-port/; this historical verifier is not current CI
non-image equivalence evidence after that intentional change.
