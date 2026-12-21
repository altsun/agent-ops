# Repository instructions

Follow docs/agent-ops-implementation-spec.md and IMPLEMENTATION_PLAN.md. Keep cost calculation in PostgreSQL NUMERIC and wire contracts in schemas/. Missing usage and prices remain unknown; retries keep event IDs. Never persist raw prompts, responses, credentials or personal paths in telemetry. Capture must not use the network and must fail open. Tests must isolate user configuration and mark synthetic fixtures outside the production envelope. Do not deploy production or install global hooks/tasks without explicit permission.

Follow catalog/rules/core/git.md and catalog/rules/core/verification.md for
changes here. See verification/provenance/README.md for release checks.

Follow [the CodeRabbit PR review rule](catalog/rules/core/coderabbit.md) when creating a pull request.
