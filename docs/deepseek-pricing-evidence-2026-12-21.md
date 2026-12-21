# DeepSeek API price evidence snapshot (reviewed 2026-12-21)

This file records the public provider documents used for the importable
DeepSeek production catalog `config/deepseek-pricing-import.2026-12-21.json`.
It is an operator evidence snapshot, not a provider invoice or an assertion
that the provider has billed any particular request this way.

Sources fetched on 2026-12-21 (Asia/Saigon):

- Models & Pricing: <https://api-docs.deepseek.com/quick_start/pricing/>
- 2026 public holiday notice:
  <https://en.bjhd.gov.cn/workinginhaidian/supportingservices/publicholidays/202512/t20251211_4797062.shtml>

The English pricing page listed these USD rates per 1M tokens. The model table
named `deepseek-flash` and `deepseek-v4-pro`, and footnote (1) said the legacy
names `deepseek-v4-flash` and `deepseek-v4-flash-vision-exp` are still accepted
and billed at the Flash price.

| Band | Flash cache hit | Flash cache miss | Flash output | V4 Pro cache hit | V4 Pro cache miss | V4 Pro output |
|---|---:|---:|---:|---:|---:|---:|
| peak | 0.006 | 0.30 | 1.20 | 0.044 | 1.32 | 3.96 |
| off-peak | 0.003 | 0.15 | 0.60 | 0.022 | 0.66 | 1.98 |

Footnote (2) on that page: "Off-peak rates are half of the peak rates. Peak
hours are 01:00 - 04:00 and 06:00 - 10:00 UTC, Monday through Friday, excluding
Chinese public holidays. All other hours are off-peak, including weekends and
Chinese public holidays in full." In Asia/Shanghai those windows are
09:00-12:00 and 14:00-18:00.

The 2026 State Council notice listed these holiday periods (inclusive):

- 2026-01-01 to 2026-01-03
- 2026-02-15 to 2026-02-23
- 2026-04-04 to 2026-04-06
- 2026-05-01 to 2026-05-05
- 2026-06-19 to 2026-06-21
- 2026-09-25 to 2026-09-27
- 2026-10-01 to 2026-10-07

Scope and limits of the catalog:

- `verified_at` and `effective_from` are both `2026-12-05T01:36:00Z`, the
  observation cutoff recorded by the earlier checked-in preview snapshot
  `config/pricing.deepseek.prototype.2026-12-05.json`. The rates above were
  re-read from the same official page on 2026-12-21 and were unchanged.
  Neither timestamp claims the provider's actual historical effective date.
- `effective_to` is `2026-12-31T16:00:00Z` (2027-01-01 00:00 Asia/Shanghai).
  The calendar covers Beijing dates 2026-01-01 through 2026-12-31. Usage
  outside that interval stays unpriced until a new reviewed snapshot is
  imported.
- The page does not state whether the provider attributes a request that
  crosses a band boundary to its start, completion, or another server instant.
  The catalog therefore enables only a labelled `api_estimate`: an operator
  attestation wins when present; otherwise a provider-stamped event timestamp
  (`time_source='provider'`) is used as a tariff-time proxy. Capture-clock
  events require a reviewed attestation. Band-boundary requests may differ
  from an invoice.
- This is for text tokens only. It does not model standalone Search/Fetch,
  file parsing, speech, or the provider's CNY-denominated pricing page.
