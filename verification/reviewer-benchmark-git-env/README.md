# Offline reviewer benchmark Git child boundary

Risk L3; stacked on #140 exact `77a844aa781191318927de31d14c84c9b3940acd`. The offline reviewer benchmark previously removed inherited GIT_* keys but passed all other caller environment values to an unqualified `git` executable. A synthetic-only baseline replay demonstrates inherited sentinel and unqualified launch without executing Git or any reviewer. The patch selects an absolute explicitly listed PATH executable, not implicit cwd or relative PATH entries, rejects unsupported Windows wrappers/UNC resolution and delimiter-containing PATH components (including resolved symlink/junction targets and SystemRoot), and admits only native bootstrap + fixed Git restriction variables, with explicit optional object directory. It preserves local Git arguments and #140 nonblocking pipe deadline.

## Formal evidence

The independent environment oracle enumerates 4,096 states (10 ambient key presence flags, OS, explicit object directory): 3,072 accepted, 1,024 refused for Windows missing system root. Output must equal the exact fixed/OS bootstrap projection, not only omit one canary. Ten relative/UNC/system-root/delimiter controls, six inert executable PATH-selection controls including a synthetic resolved delimiter target (no candidate executable run), one synthetic actual-function launch boundary, three exact source identity controls, nine targeted mutation controls. Baseline replay uses exact prior source digest and compiles only the named old function. Source SHA-256 `8acf41578fa6ae211124de44dcad90bcbb5772a24abfe913221caa85d8f94c72`. Re-pin the existing #140 formal checker to this full source because a helper in the same file changed, and re-run that unrelated-but-affected property.

```sh
python -I verification/reviewer-benchmark-git-env/baseline-replay.py
python -I verification/reviewer-benchmark-git-env/check.py
python -I -O verification/reviewer-benchmark-git-env/check.py
python -I verification/reviewer-benchmark-deadline/check.py
python -I -O verification/reviewer-benchmark-deadline/check.py
python -m unittest discover -s tests -p test_deepseek_review_benchmark.py
python verification/reviewer-benchmark/check.py
```

This is local defensive verification, not proof that caller PATH, an installed executable, its loader/dependencies, system bootstrap values or Git repository/config are independently trustworthy. Absolute/explicit selection is not a signature or executable content attestation. UNC and relative strings are rejected on Windows; mapped drives/mount identity and symlink/junction provenance are not established. Git binary and local metadata are still trusted inputs; no real reviewer or provider call is made. Parent process authority, descendant lifetime, native OS network isolation and all security-gate scopes remain separate. Worktree/source fixture tests use only synthetic disposable Git repos.
