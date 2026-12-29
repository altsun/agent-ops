# Repository Size Budget (P0 advisory)

- This opt-in shared rule is warning-only. It creates no merge, release, hook,
  scanner or CI blocking authority. A proposed HOLD is a review signal, not an
  enforced gate. Any blocking rollout or per-repository operational budget
  adoption requires separate explicit approval.
- Distinguish GitHub-reported repository size (KB, decimal MB = KB / 1,000;
  1 GB = 1,000 MB) from raw uncompressed Git object bytes (MiB = 1,048,576
  bytes), and from disk, pack, clone, checkout, or LFS external content sizes.
- Default warning / proposed HOLD at or above: repository 500 MB / 5 GB;
  each new Git blob 10 MiB / 50 MiB; sum of distinct new Git blobs introduced
  by a PR 25 MiB / 100 MiB. Review comparable repository growth at +25 MB
  across 7 days or +100 MB across 30 days; absent comparable data is unknown.
- New PR blobs are the unique blob OIDs reachable from the exact head commit's
  full history but not the exact base commit's full history. Include temporary
  additions later deleted, renames, merges, and deduplicate repeated content.
  Never substitute a working-tree/path diff for object history. Incomplete,
  shallow, missing or unverified history must not be reported as clean.
- LFS pointers are Git blobs; their declared external content is not proven
  available or measured by pointer size. Do not automatically migrate LFS,
  rewrite history, delete refs/data or force-push to reduce size.
- Separate archived scope. Budget overrides and exception declarations must
  specify exact repository, scope, reason, approving authority and expiry;
  expired, ambiguous, out-of-scope or above-ceiling exceptions are not applicable.
  Exceptions do not turn unknown evidence into verified evidence.
- Use the local read-only reporter and reviewed schema described in
  verification/repository-size-budget/README.md. Retain only bounded private
  aggregate observations outside Git; never store raw source, credentials,
  individual object inventories or unbounded telemetry/cache history.
- Adoption uses the existing shared catalog rule selection and exact revision
  pin, with a preview and native managed-output ownership checks. No consumer
  sync or rule automation follows merely from publishing this rule.
