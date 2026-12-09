# One-case manual reviewer / Chạy thử reviewer trên một PR

This staging tool has **no live transport**: it never reads an API key, calls a provider,
publishes a GitHub comment or runs on a PR event. The default prints hashes and reservation
metadata only. A simulation consumes one attempt in the same local SQLite ledger even if
the result is invalid, truncated, failed, or interrupted after reservation.

Đây là công cụ chuẩn bị **chưa gọi API thật**: không đọc API key, không gửi mã ra ngoài,
không tự đăng comment và không tự chạy khi có PR. Mặc định chỉ in mã băm và mức dự trù.
Mỗi sổ SQLite chỉ chấp nhận một lượt mô phỏng, kể cả khi lỗi, phản hồi bị cắt hoặc
tiến trình dừng giữa chừng sau khi giữ lượt.

## Manual input / Đầu vào thủ công

Create `selection.json` locally. The fields are:

- `repo`, `pr`, `base_sha` (unique merge-base), `head_sha`, `repository_private: false`,
  `pr_state: "open" | "closed"`, `kind: "behavior"`.
- `context` with exactly `requirement` and `verification`, each an object with
  `path`, `first`, `last` (inclusive line range in the pinned HEAD).
- `input_token_bound` (operator estimate, max 20,000) and `budget_microusd` (offline reservation).
  The canonical provider body also has an independent byte cap; neither is a billed-price guarantee.

Người chạy phải kiểm tra repo thực sự công khai, đối chiếu đúng repo/PR/HEAD/base trên GitHub
và rà nguồn trước. Các trường visibility và commit được đối chiếu với thông tin do người chạy
cung cấp, **không phải xác nhận trực tiếp từ GitHub**. Dùng SHA đầy đủ, không dùng tên nhánh.
Hai đoạn ngữ cảnh phải trỏ vào file thuộc commit đó, không chép nhận xét hay đáp án reviewer.

Use a local checkout with both commits, the verified full GitHub head as `HEAD_SHA`,
and a single ledger in an operator-only directory. Never publish the source selection or ledger.

```sh
python scripts/run_deepseek_review_manual.py selection.json ./checkout --expected-head "$HEAD_SHA"
python scripts/run_deepseek_review_manual.py selection.json ./checkout --expected-head "$HEAD_SHA" \
  --approval "$APPROVAL_SHA256" --ledger ./private/once.sqlite3 --fake-response fake.json
```

The simulator expects a JSON string containing a synthetic provider response (or JSON
`null` for a failed transport). A complete synthetic receipt is **not** an observed DeepSeek
review or comparison score. Real runs and publishing need separate approval. Preserve the
same ledger; deleting it or selecting another file resets the local reservation boundary.

Receipt mô phỏng không phải kết quả DeepSeek thật và không được đưa vào điểm benchmark.
Muốn chạy thật hoặc đăng kết quả phải duyệt riêng. Giữ nguyên sổ khi chạy lại; tạo sổ khác
sẽ làm mất chốt chống chạy lặp.

## Bounded verification / Kiểm chứng hình thức hữu hạn

Run `python verification/reviewer-manual/check.py`. The checker compares real admission
and SQLite reservation code with independent bounded oracles: 648 combinations for public
allowlist/behavior/exact HEAD, and 40 transitions including wrong digest, replay, a pending
reservation and all terminal outcomes. All five deliberately broken variants are rejected.
The CLI tests also race two real processes against one ledger and reject invalid results.

Kiểm chứng bao phủ 648 tổ hợp điều kiện đầu vào và 40 bước đặt lượt/thử lại; phát hiện cả
5 đối chứng sai. Kiểm tra hồi quy còn chạy hai tiến trình tranh cùng một sổ. Phạm vi hữu hạn:
không chứng minh metadata người chạy khai là đúng, tính toàn vẹn nếu sổ bị sửa hoặc xóa,
ngữ nghĩa phản hồi, độ chính xác reviewer hay chi phí của API thật.
