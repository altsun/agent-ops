// Pagination and civil-month arithmetic; no I/O or report API entry points.
export const DASHBOARD_PAGE_SIZE = 100;
// A canonical positive decimal keeps the largest PostgreSQL offset within JS's
// exact integer range. It is a ceiling on syntax, not a maximum group count.
export const DASHBOARD_MAX_PAGE = 9_999_999_999;
export function dashboardPage(value) {
  if (value === null) return 1;
  return /^[1-9][0-9]{0,9}(?![\s\S])/.test(value) ? Number(value) : null;
}

export function monthOptions(now) {
  // Vietnam's civil month starts at 00:00 UTC+07:00, not at 00:00 UTC.
  const local = new Date(now.getTime() + 7 * 3600_000);
  const month = (delta) => new Date(Date.UTC(local.getUTCFullYear(), local.getUTCMonth() + delta, 1)).toISOString().slice(0,7);
  const edge = key => new Date(`${key}-01T00:00:00+07:00`).toISOString();
  return [0,-1,-2].map(delta => ({key:month(delta),from:edge(month(delta)),to:edge(month(delta+1))}));
}
