// Keep both reads in a dashboard refresh admissible. This is a local
// preflight; PostgreSQL separately enforces the same bound across instances.
export function makeDashboardAdmission() {
  let active = 0;
  return async function admit(run) {
    if (active >= 2) throw Error('dashboard_capacity');
    active++;
    try {
      return await run();
    } finally {
      active--;
    }
  };
}

// The two-int advisory key space is separate from the bigint keys used by
// ingestion and management. CASE tests the second slot only if the first is
// busy, and evaluates the report subquery only after a slot is acquired.
export function admittedDashboardSql(reportSql) {
  // reportSql comes only from internal projections, never from the request.
  return `SELECT CASE WHEN
    (CASE WHEN pg_try_advisory_xact_lock(1095713875, 1) THEN true
          ELSE pg_try_advisory_xact_lock(1095713875, 2) END)
    THEN to_jsonb(ARRAY(SELECT to_jsonb(report_row) FROM (${reportSql}) AS report_row))
    ELSE NULL::jsonb END AS report_rows`;
}

export function unwrapDashboardRows(rows) {
  // A denied operation is not a successful empty report.
  const payload = rows.length === 1 ? rows[0]?.report_rows : null;
  if (!Array.isArray(payload)) throw Error('dashboard_capacity');
  return payload;
}
