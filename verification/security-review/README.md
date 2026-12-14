# Security-only reviewer / Reviewer chuyên về bảo mật

## English

This opt-in offline profile reuses the existing DeepSeek pilot's allowlist,
request builder, budget and line-anchor validation. The system prompt scopes
findings to authorization, credentials in logs, private data and unsafe
defaults. It treats diff text as data and asks for defensive corrections only.
The command accepts synthetic fixture packs and reports category counts and
changed-line anchors. It does not echo diffs or model prose, read credentials,
execute findings, call a provider, post PR comments, or change a CI gate.

```sh
python scripts/deepseek_security_review.py tests/fixtures/security-review/pack.json
python scripts/deepseek_security_review.py tests/fixtures/security-review/pack.json \
  --approval <approval_sha256-from-preview> \
  --fixture-response tests/fixtures/security-review/responses.json
python verification/security-review/check.py
python -m pytest tests/test_deepseek_security_review.py
```

The positive example is an owner-only export mode regression inspired by
Agent Ops #55, not copied telemetry. The matched safe example is clean and the
dependency-only example is skipped. The SHA-256 digest binds the request
profile and contents; it is not a signature or access credential.

**Bounded verification:** the checker enumerates 1,024 combinations of the two
synthetic markers, profile digest, edit after preview, response head,
category, anchor, duplicate, reservation budget and fix presence. The
implementation must accept exactly the conjunction of all ten conditions.
All states passed. The checker rejects three deliberately weakened gates
that ignore the digest, category or response commit. This does not establish
that a real model finds vulnerabilities, that a report is semantically true,
or that declared synthetic/public/closed metadata is authentic. Do not supply
private code, actual credentials or real telemetry. There is no live path in
this tool.

## Tiếng Việt

Chế độ chạy ngoại tuyến khi gọi thủ công, dùng lại danh sách repo cho phép,
bộ tạo yêu cầu, giới hạn ngân sách và kiểm tra dòng thay đổi của DeepSeek
pilot. Prompt chỉ xét quyền truy cập, lộ thông tin xác thực trong log, dữ
liệu riêng tư và mặc định thiếu an toàn. Diff là dữ liệu, không phải chỉ
lệnh. Kết quả chỉ gồm số phát hiện theo nhóm và vị trí dòng; không in diff
hay văn bản phản hồi, đọc API key, chạy lệnh trong kết quả, gọi API, đăng
comment hay đổi điều kiện CI.

Dùng bốn lệnh ở trên, thay giá trị `<approval_sha256-from-preview>` bằng mã
trả về từ lệnh đầu. Bộ dữ liệu giả có một ca quyền file export lấy cảm hứng
từ Agent Ops #55, một ca an toàn tương ứng và một ca chỉ nâng dependency
được bỏ qua. Mã SHA-256 gắn với chế độ và nội dung, không phải chữ ký hay
thông tin xác thực.

**Kiểm chứng hữu hạn:** 1.024 tổ hợp kiểm tra hai nhãn dữ liệu giả, mã duyệt,
chỉnh sửa sau preview, commit phản hồi, nhóm lỗi, dòng thay đổi, lỗi lặp,
ngân sách và mô tả cách sửa. Chỉ chấp nhận khi cả mười điều kiện cùng đúng.
Tất cả tổ hợp đạt; ba đối chứng sai bỏ qua mã duyệt, nhóm lỗi hoặc commit
đều bị phát hiện. Kết quả không đo khả năng tìm lỗi của model thật, không
chứng minh nhận định đúng và không xác thực nhãn dữ liệu do người dùng
khai báo. Không dùng code riêng tư, secret hoặc log thật.
