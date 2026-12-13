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
  const group_key="11111111-1111-4111-8111-111111111111";
  if (url.pathname === "/v1/dashboard/projects")
    return Response.json({schema_version:1,limit:1000,rows:[{id:group_key,slug:"Demo <example>"}]});
  const usage=url.pathname==="/v1/dashboard/usage";
  return Response.json({
    schema_version:1,metric:usage?"usage":"api_equivalent",
    from:url.searchParams.get("from"),to:url.searchParams.get("to"),timezone:url.searchParams.get("timezone"),
    coverage:"received_events_only",
    page:Number(url.searchParams.get("page")??1),has_more:false,
    totals:usage?{usage_events:"15",input_tokens:"90071992547409930001",output_tokens:null}:{unpriced_events:"5"},
    rows:[usage ? {group_key,project_label:"Demo <example>",usage_events:"12",input_tokens:"90071992547409930001",output_tokens:null} :
      {group_key,project_label:"Demo <example>",known_amount:"1.123456789012345678901234",currency:"USD",priced_events:"10",unpriced_events:"2"}],
  });
}
