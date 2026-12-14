# Optional second opinion on a pull request

Codex remains the normal reviewer. Once the CodeRabbit GitHub App is enabled for
only the public altsun/agent-ops repository, use `@coderabbitai review` on an
individual ready PR when you want an extra opinion. Start with one substantial
PR. No automatic analysis on open or push, no merge check, and no automatic
approval or code fix are intended. Do not install on all repositories or on
private/company repositories as part of this setup.

The plan is CodeRabbit's free public-repository tier, not a paid subscription.
Before installing, merge the manual-only defaults and verify the application
presents an explicit repository-only permission scope. Verify afterwards that
a regular PR does not auto-trigger a review and an explicit request does.
The configuration check does not certify hosted behavior or service-side overrides.

References: [CodeRabbit for open source](https://www.coderabbit.ai/oss) and
[configuration reference](https://docs.coderabbit.ai/reference/configuration).
