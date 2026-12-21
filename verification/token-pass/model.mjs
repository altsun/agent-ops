// Offline Vercel Token Pass allowance simulation; no client, credentials, or price conversion.
// Time is UTC integer minutes; amounts are provider-observed abstract integer units.
export const subscription = Object.freeze({
  base: Object.freeze({monthlyTeamFeeCents: 500, windowMinutes: 300, windowFraction: "1/5"}),
  plus: Object.freeze({monthlyTeamFeeCents: 2000, windowMinutes: null, windowFraction: null}),
});
export function assess(s, r) {
  const nat = x => Number.isSafeInteger(x) && x >= 0;
  const result = (kind, reasons = [], status = null, next = null) =>
    ({kind, reasons, status, next});
  if (!s || !r || !["base", "plus"].includes(s.plan) ||
      ![s.from, s.until, s.allowance, s.spent, r.at, r.debit].every(nat) ||
      s.from >= s.until || s.allowance === 0 || s.spent > s.allowance ||
      r.at < s.from || r.at >= s.until || r.debit === 0 ||
      !["scoped", "standard"].includes(r.credential) ||
      r.active !== true || r.featured !== true || r.paidFallbackAuthorized !== false ||
      s.cycleObserved !== true || (s.plan === "base" && s.windowObserved !== true))
    return result("unknown");
  const cap = Math.floor(s.allowance / 5);
  const prior = s.window;
  if (s.plan === "plus" ? prior !== null :
      cap === 0 || s.allowance % 5 !== 0 || (prior !== null &&
        (!prior || !nat(prior.start) || !nat(prior.used) ||
          prior.start < s.from || prior.start > r.at || prior.used === 0 ||
          prior.used > cap || prior.used > s.spent)))
    return result("unknown");
  const inWindow = prior !== null && r.at - prior.start < 300;
  const window = s.plan === "base" ? (inWindow ? prior : {start: r.at, used: 0}) : null;
  const monthLeft = s.allowance - s.spent;
  const windowLeft = window ? cap - window.used : Infinity;
  const reasons = [];
  if (r.debit > monthLeft) reasons.push("month");
  if (r.debit > windowLeft) reasons.push("window");
  if (reasons.length) {
    const status = r.credential === "scoped" && reasons.length === 1
      ? (monthLeft === 0 ? 403 : windowLeft === 0 ? 429 : null)
      : null;
    return result(r.credential === "standard" ? "metered-fallback-blocked" : "blocked", reasons, status);
  }
  // Do not infer provider routing, even with capacity. Commit only known pass-funded usage.
  if (r.servedBy !== "token-pass") return result("unconfirmed");
  return result("covered", [], null, {
    ...s, spent: s.spent + r.debit,
    window: window ? {start: window.start, used: window.used + r.debit} : null,
  });
}

