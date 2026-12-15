// Synthetic demonstration of formal verification, controls, and an independent oracle.
// The reachable-state search is exhaustive for this finite model; oracle traces are bounded.
// Run: node verification/shared-rule/check-non-vacuity.mjs
function verify() {
  const cap = 3;
  const events = ["failure", "success"];
  const initial = { retries: 0, active: true };
  const key = (s) => `${s.retries}:${s.active}`;
  function step(s, event, limit) {
    if (!s.active) return s;
    if (event === "success" || s.retries >= limit) {
      return { retries: s.retries, active: false };
    }
    return { retries: s.retries + 1, active: true };
  }
  function explore(limit, alphabet) {
    const seen = new Map([[key(initial), initial]]);
    const queue = [initial];
    let violation = false;
    let witness = false;
    for (let i = 0; i < queue.length; i++) {
      const s = queue[i];
      if (s.retries > cap) violation = true;
      for (const event of alphabet) {
        if (s.active && s.retries === cap && event === "failure") witness = true;
        const next = step(s, event, limit);
        if (!seen.has(key(next))) {
          seen.set(key(next), next);
          queue.push(next);
        }
      }
    }
    return { states: seen.size, violation, witness };
  }
  // Independent closed-form oracle: count only failures preceding the first success.
  function oracle(trace) {
    const success = trace.indexOf("success");
    const failures = success === -1 ? trace.length : success;
    return {
      retries: Math.min(failures, cap),
      active: success === -1 && failures <= cap,
    };
  }
  const traces = [[]];
  for (let i = 0; i < traces.length; i++) {
    if (traces[i].length < 5) {
      for (const event of events) traces.push([...traces[i], event]);
    }
  }
  function mismatches(limit) {
    return traces.filter((trace) => {
      const actual = trace.reduce((state, event) => step(state, event, limit), initial);
      return key(actual) !== key(oracle(trace));
    }).length;
  }
  function require(condition, message) {
    if (!condition) throw new Error(message);
  }
  const valid = explore(cap, events);
  const invalid = explore(cap + 1, events);
  const vacuous = explore(cap, ["success"]);
  const wrong = mismatches(cap + 1);
  require(!valid.violation && valid.witness, "known-valid model rejected");
  require(invalid.violation, "known-invalid model accepted");
  require(!vacuous.violation && !vacuous.witness, "vacuity mutation not exposed");
  require(traces.length === 63 && mismatches(cap) === 0, "oracle mismatch");
  require(wrong > 0, "oracle did not reject off-by-one mutation");
  return [
    `PASS positive control: ${valid.states} reachable states; retry bound holds; cap-failure witness exists`,
    `PASS negative control: ${invalid.states} reachable states; off-by-one violates retry bound`,
    `PASS non-vacuity control: ${vacuous.states} reachable states; success-only assumption hides failure path`,
    `PASS independent oracle: ${traces.length} traces through length 5; zero mismatches`,
    `PASS oracle negative control: ${wrong} mismatching traces for off-by-one mutation`,
    "LIMIT: finite synthetic retry model only; no production scheduler, agent compliance, or general proof of policy semantics",
  ];
}

for (const line of verify()) console.log(line);
