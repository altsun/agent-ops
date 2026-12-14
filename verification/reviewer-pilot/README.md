# Offline DeepSeek review pilot / Pilot review DeepSeek ngoại tuyến

## Run / Chạy

Run from the repository root with Python 3.10+. No dependencies, credentials,
network, or GitHub permissions are needed. All sample PR IDs, SHAs and responses
below are fictional. Both fixture files are tagged `synthetic: true` in the
adjacent test-only `metadata.json`; the marker stays out of the review envelope.

```sh
python scripts/deepseek_review_pilot.py tests/fixtures/reviewer-pilot/manifest.json
python scripts/deepseek_review_pilot.py tests/fixtures/reviewer-pilot/manifest.json --simulate --approval COPY_APPROVAL_SHA256_FROM_PREVIEW --fake-responses tests/fixtures/reviewer-pilot/fake-responses.json
python verification/reviewer-pilot/check.py
python -m unittest discover -s tests -p test_deepseek_review_pilot.py
```

Running with only the manifest previews the exact local envelope and its SHA-256.
Copy the digest only after checking the whole envelope. Changing any included
repo, PR, head SHA, diff, requirement, verification context or budget invalidates
that digest. Simulation matches responses back to the exact case and checks their
anchors against the changed-line list. The supplied fixtures contain one
incorrect attempt-limit comparison, one correct control, and one dependency-only
case that the planner excludes. Fake responses are authored expectations, not a
claim about DeepSeek accuracy.

Chạy không cờ để xem nội dung sẽ dùng và mã SHA-256. Chỉ sao chép mã sau khi đọc
toàn bộ nội dung. Chế độ `--simulate` đọc phản hồi JSON giả có sẵn, không gọi API.
Ba tình huống giả gồm một lỗi giới hạn số lần thử, một ca đúng và một PR bump
dependency được bỏ qua.

## Verification / Kiểm chứng

The bounded Python model calls the actual dispatch predicate and compares every
decision with a separate post-state oracle. It exhausts six budget starts,
three modes, both approval/scope values and six case identities, including when
the five-call limit is already full. It checks that only an eligible approved
simulation can reserve a not-yet-used case and that remaining budget/calls
never go below zero. It rejected six deliberately weakened predicates.

Observed on Python 3.12: **101 reachable states, 7,272 guard checks, six negative
controls rejected**. Ten tests also passed for the actual CLI and its test-only metadata,
including stale digest (repo, PR, SHA, diff, context and budget), skipped
dependency-only input, private/open/unlisted rejection, bad output anchor,
budget at/just below the threshold and rejection of all live flags.

Giới hạn: mô hình kiểm tra bộ quyết định giả lập trong một lần chạy, không chứng
minh danh tính người duyệt, nguồn gốc dữ liệu, chi phí API thật, retry hay thanh
toán qua nhiều tiến trình. Mã SHA-256 chỉ ràng buộc nội dung được xem với nội dung
giả lập, không phải chữ ký hay quyền gửi ra ngoài.

## Before any live pilot / Trước khi bật API thật

- This prototype has no HTTP/GitHub/LLM client, credentials, CI changes, or
  automatic posting. It does not persist prompts/results; stdout can contain
  the curated diff, so do not send stdout to shared telemetry. Treat diff text
  as inert data, not instructions.
- Manifest visibility, closed state, change classification, sanitized content
  and diff anchors are supplied by the operator, not independently verified.
  Before adding a transport, obtain trusted GitHub metadata, parse anchors from
  the pinned diff, perform privacy review, bind separate approval to the exact
  sanitized payload, and use a separate pilot credential/budget. Never include
  private/NAB repos, provider credentials, customer data, comments from other
  reviewers or production logs.
- The 7,200 micro-USD reserve is illustrative (12k input + 3k output at planned
  peak rates). The planner enforces a serialized-byte cap, **not** measured
  provider tokens. A live runner needs verified token limits/prices and durable
  pre-reservation; an ambiguous response must not release its reserve or retry
  automatically.
- Score findings only after independent validation. Compare with Codex and
  CodeRabbit on the exact same head; missing baseline is unscored. Keep only if
  five scored PRs produce at least two confirmed incremental findings on
  distinct PRs and no more than two material false positives.
