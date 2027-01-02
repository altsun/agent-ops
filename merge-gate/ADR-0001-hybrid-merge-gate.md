# ADR-0001: Hybrid Fail-Closed Merge Gate

## Status

Accepted for the source implementation and workflow rollout. Native
administrative activation is **not** accepted or applied by this ADR.

## Context

The twelve in-scope repositories previously required pull requests but did not
all have required status checks. Private repositories are limited by their
GitHub plan and return HTTP 403 for ruleset/branch-protection APIs. A single
naive `always()` final job would trust a check name and a workflow conclusion,
which is not sufficient evidence for a fail-closed gate. Pull-request code must
not run in a privileged context, and private repository details must not be
published to this public repository.

## Decision

Use a Hybrid Policy Distribution Architecture:

- canonical policy, reference evaluator, schema, reusable workflow, public
  profiles, drift auditor and formal model in Agent Ops;
- a trusted default-branch bridge in each consumer, pinned to a full Agent Ops
  SHA, that observes Actions metadata without checking out the PR;
- a pure, deterministic evaluator that binds repository, PR, revision,
  workflow identity/content digest, matrix legs and review attestation;
- consumer-owned additive profiles for commands, thresholds and local job
  inventory;
- private canonical profiles kept in the private consumer repository;
- an agent-side preflight fallback for plan-limited private repositories;
- read-only activation templates and current-state snapshots; no live branch
  rules are changed by this repository.

The check is always completed with `success` for ELIGIBLE, `action_required`
for HOLD and `failure` for BLOCK. The evaluator evaluates dependencies even
when a required workflow failed or was cancelled, because the trusted bridge
is triggered by the completed run and recomputes all required evidence; it
never relies on the bridge workflow's overall conclusion.

## Consequences

Positive consequences are deterministic, testable decisions, explicit evidence
binding and a reusable path for public and private consumers. Trade-offs are
the GitHub API in the trusted computing base, same-application check-name
spoofing risk until a dedicated check producer exists, and the need to update
canonical digests when a required workflow changes. The private fallback is
deliberately classified as AGENT_ENFORCED and never represented as native
enforcement.
