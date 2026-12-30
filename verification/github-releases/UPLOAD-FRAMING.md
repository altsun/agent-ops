# Synthetic release upload framing regression (L3)

Scope: offline verification fixture only; no publisher, workflow, release gate,
tag, asset, package, or other runtime changes. Exact base
`596f25bd07a89fb29e0d5d5918aacbf7eae33d38`, tree
`19442fe275d90969d0493a6a4a64e158ae5464e7`.

## Observed failure and hypothesis

The exact post-merge Windows client job
[163173584449](https://github.com/altsun/agent-ops/actions/runs/52723107471/job/163173584449)
failed with `FAIL: identity mutant expected wrong draft upload`
(842 passed, 17 skipped, 3 deselected, one failed in 285.85s).
The previous exact PR tree passed its
[Windows job](https://github.com/altsun/agent-ops/actions/runs/52719777585/job/163162352331)
(843 passed, 17 skipped, 3 deselected in 331.40s). The source had an
observable framing defect: the fake HTTP/1.1 upload handler could emit an early
404 or 422 before consuming the nonempty synthetic POST body. Closing with
unread bytes may disrupt receipt of the error response. The hosted report hid
the underlying publication error reason, so a connection reset is a causal
hypothesis, not a proven hosted event. Eight native Windows baseline loopback
identity-mutant executions all received 404 with two POSTs and no PATCH:
the intermittent hosted symptom was **not** reproduced locally.

## Invariant and method

For a complete, recognized synthetic upload request with declared length in
[0, 1048576], the actual mock must consume exactly that many bytes once before
its first response, regardless of the independently specified status:
missing release -> 404; existing duplicate name -> 422; existing release with
new name -> 201. No asset mutation on either rejection; successful request
adds the exact payload digest and length. Invalid/negative/oversized lengths
or truncated bodies refuse the fixture before a normal response or asset
mutation. This is a bounded test fixture contract, not a real API request
policy or a production upload limit.

The framing oracle uses the literal status truth table and instrumented stream
and response events of the actual handler, not its path/selection logic.
Three fixed payload sizes (0, 3, 1048576) across three outcomes give 9 worlds;
the exact old handler extracted from the base Git object mismatched all six
404/422 worlds and the corrected handler mismatched none (FP/FN=0 within
these bounded worlds). Four reason-specific invalid framing controls check no
response/asset change. Two loaded actual-source mutants moving the read after
early exits or duplicating it yield 6/9 respectively 9/9 mismatches. A
separate actual loopback identity mutant must receive the exact 404 and the
two ordered POST paths, with no PATCH; the unmutated release identity control
still rejects the replacement before any upload in the existing full harness.
This directly witnesses the relevant positive and negative paths without
weakening the historical release verifier or changing its evidence bytes.

Run offline (synthetic data and loopback only):

```powershell
python -I -B verification/github-releases/check-upload-framing.py
python -I -B -O verification/github-releases/check-upload-framing.py
python -I -B verification/github-releases/check.py --evidence-out <scratch>/release.json
python -m pytest -q tests/test_github_releases.py
```

The historical `evidence.json` remains unchanged; this is supplemental
evidence. Local Windows normal/optimized supplemental checks each passed
9 literal worlds, 4 invalid framing controls, 2/2 source mutants, and all
8/8 actual loopback identity-mutant requests (exact 404, two POSTs, no PATCH).
The test also runs from the ordinary pytest suite; no CI trigger is added.

Limits: synthetic bounded oracle shares Python stream/HTTP abstractions with
the fixture; not proof of all network behavior, TCP reset recovery, GitHub
API, hosted runners, actual release identity or provider state. No actual
hosted rerun, no real credentials/network endpoint/tag/release/asset writes.
UI verification not applicable. The unchanged historical evidence and
existing gate model/oracles remain distinct from these supplemental controls.
