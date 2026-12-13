export const AUD = "a".repeat(64);
export const EMAIL = "owner@example.test";
export const NOW = new Date("2026-12-31T17:01:00.000Z");
export const env = {
  DASHBOARD_OWNER_EMAIL: EMAIL,
  DASHBOARD_ACCESS_AUD: AUD,
  DASHBOARD_MODE: "live",
  DASHBOARD_REPORT_ORIGIN: "https://reports.example.test",
  DASHBOARD_REPORT_TOKEN: "fixture-only-never-a-real-secret",
};
export const context = {access:{aud:AUD,async getIdentity(){return {email:EMAIL};}}};
export function fakeReport(input) {
  const url = new URL(input);
  if (url.pathname === "/v1/dashboard/projects") return Response.json({rows:[{id:"fixture-project",slug:"Demo <example>"}]});
  return Response.json({
    metric:url.pathname==="/v1/dashboard/usage"?"usage":"api_equivalent",
    from:url.searchParams.get("from"),to:url.searchParams.get("to"),timezone:url.searchParams.get("timezone"),
    coverage:"received_events_only",
    rows:[{group_key:"fixture-project",usage_events:"12",input_tokens:"90071992547409930001",
      output_tokens:null,known_amount:"1.123456789012345678901234",currency:"USD",
      priced_events:"10",unpriced_events:"2",raw:"private-unrelated-field"}],
  });
}
