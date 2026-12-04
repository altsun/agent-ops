---
name: capture-knowledge
description: >-
  Capture durable, reusable knowledge from completed work in the user's
  Documents Git repository, writing technical notes in English. Use after a
  non-trivial debugging or implementation discovery, an architecture or tooling
  decision, a project lesson, or when the user asks Codex to remember or
  document something. Skip transient status, duplicates, unverified claims,
  secrets, private data, raw prompts or responses, and logs unless a sanitized
  excerpt is required.
---

# Capture Knowledge

Turn verified knowledge from the current work into a concise note that will be
useful in a later session. Capture only durable knowledge; do not create a diary
entry after every task.

## Decide whether it is worth saving

Capture a fact or lesson when it is likely to remain useful and is either:

- a verified root cause, fix, failure mode, or recovery procedure;
- a non-obvious command, configuration rule, constraint, or integration detail;
- an architecture decision, invariant, tradeoff, or project-specific lesson;
- a reusable workflow or checklist validated during the work; or
- knowledge the user explicitly asks to remember.

Do not capture routine task status, commit summaries, temporary output, facts
already documented in the repository, or unverified guesses. Prefer updating an
existing note over creating a near-duplicate. If the conclusion is still
uncertain, record the open question only when that uncertainty is itself useful;
label it clearly as unverified.

Treat dates, versions, prices, provider behavior, and other changing facts as
time-sensitive. Include the date verified and a primary-source link. Never save
secrets, credentials, tokens, private keys, personal paths, customer data, raw
prompts or responses, or unsanitized logs.

## Resolve the Documents repository

Resolve the repository before writing. Do not search the whole filesystem and do
not create a new Documents repository implicitly.

1. If `DOCUMENTS_REPO` is set, treat it as the repository path.
2. If the current Git worktree itself is the Documents repository, use its root.
3. Otherwise, check the sibling directory `documents` of the current Git root.
4. Confirm the selected root is a Git repository and contains the Documents
   structure (`notes/`, `projects/`, `resources/`, and `inbox/`). Read its
   `AGENTS.md` before editing.

If the repository cannot be resolved confidently, ask the user for its path.

## Choose the destination

Follow the repository's own instructions and existing layout first. Otherwise:

- Put evergreen technical or tooling knowledge in
  `notes/<topic>/<slug>.md`.
- Put a lesson tied to one codebase or project in
  `projects/<project-slug>/<slug>.md`.
- Put a summary centered on an external source in `resources/<slug>.md`.
- Use `inbox/YYYY-MM-DD-<slug>.md` only when the topic is useful but its final
  home is genuinely unclear.

Search filenames, titles, and key terms before writing. Update the closest
existing note when it already owns the topic. Use lowercase, descriptive,
ASCII kebab-case filenames for new technical notes.

## Write the note

Write all technical notes in English, including titles, headings, explanations,
and takeaways. Keep code, identifiers, proper nouns, exact error text, and the
source's quoted terminology unchanged. Write non-technical knowledge in the
user's language or the source language unless the user requests otherwise.

Use the repository's note template when it fits. A technical note normally
contains:

```markdown
# Short descriptive title

Updated: YYYY-MM-DD
Scope: Version or environment where this was verified

## Summary

The reusable conclusion in a few sentences.

## Details

The mechanism, decision, constraints, or procedure needed to apply it.

## Verification

What was observed and how it was checked.

## References

- Primary source or related local note
```

Keep the note self-contained but concise. Include exact commands only when they
are safe to reuse, and replace machine-specific paths with placeholders. Preserve
unrelated user content and link related notes instead of duplicating them.

## Finish

Report the note path and whether it was created or updated. Persistence means the
note file is written and saved; do not commit or push the Documents repository
unless the user asks for those Git operations.
