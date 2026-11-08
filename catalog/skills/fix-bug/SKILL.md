---
name: fix-bug
description: Diagnose and repair an observed failure with a reproducible regression check.
---

Reproduce the failure using isolated state. Trace the failing value to its source;
avoid hiding it with a default. Fix the responsible layer and run a regression
check that fails on the original behavior. Report the cause and validation.
