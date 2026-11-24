# Kiểm chứng callback Codex CLI ngoại tuyến trên Windows

## Chạy probe

Dùng PowerShell, Python 3.12 và một bản Codex CLI đã cài. Chuẩn bị checkout
`agent-ops` có fixture của PR #4. Để bảo đảm chặn toàn bộ kết nối ngoài loopback
trên máy thực tế, chạy trong máy ảo với mạng ngắt hoặc môi trường có chính sách
chỉ cho phép loopback. Cấu hình proxy của probe chỉ là một lớp bổ sung.

```powershell
Set-Location C:\Work\agent-ops
python scripts/probe-codex-callback.py
```

Dùng `--codex 'C:\duong-dan\codex.exe'` để chọn bản CLI cụ thể. Probe gửi
prompt tổng hợp cố định và tạo provider Responses tại `127.0.0.1` trên một
cổng tạm. Mỗi kịch bản có workspace và `CODEX_HOME` tạm riêng, biến môi trường
theo danh sách cho phép, phiên chạy ephemeral và chế độ chỉ đọc. Cờ bỏ qua
hook trust chỉ dùng cho hook nhận metadata mà probe tự tạo trong phiên đó.
Báo cáo JSON đi ra stdout. Có thể thêm `> probe-result.json` để lưu báo cáo.

Probe loại bỏ body HTTP và stdout/stderr của CLI. Hook chỉ xuất tên các trường
định danh đã chọn dưới dạng HMAC, trạng thái callback và số token theo danh sách
cho phép. Khóa HMAC được tạo mới cho mỗi lần chạy, cho phép so sánh các ID trong
cùng báo cáo. Thư mục tạm được dọn khi probe kết thúc.

## Đọc kết quả

| Kịch bản | HTTP dự kiến | Callback dự kiến | Nội dung kiểm tra |
|---|---|---:|---|
| `baseline` | 200 | 1 | Usage khớp fixture đã merge |
| `retry` | 503 → 200 | 1 | HTTP retry trước khi mở stream |
| `null_usage` | 200 | 1 | Có trường `token_usage` với giá trị `null` |
| `two_attempts` | 200 → 200 | 2 | Hai model attempt trong cùng lượt. Server trả một tên hàm tổng hợp không tồn tại để CLI thực hiện lượt gọi tiếp theo |

`matching_usage_ordinals` đối chiếu callback với phản hồi thành công đã gửi.
Hai phản hồi trong `two_attempts` dùng số input token khác nhau để kiểm tra
mỗi phản hồi có đúng một callback. `matching_http_ordinals` là các HTTP request
có giá trị định danh trùng với callback qua những trường trong allowlist.
Danh sách rỗng nghĩa là chưa tìm được liên kết bằng ID. Danh sách có nhiều
phần tử nghĩa là ID đó chưa đủ để phân biệt request. So sánh
`http_requests[].client_ids` để thấy header nào giữ nguyên sau retry hoặc qua
hai model attempt. `observed` kiểm tra chuỗi HTTP, số callback, trạng thái và
usage. Probe trả mã 1 kèm báo cáo nếu một kịch bản khác kỳ vọng.

## Kiểm thử

```powershell
python -m unittest discover -s tests -p test_probe_codex_callback.py
```

Chạy bộ hồi quy có sẵn trong checkout `agent-ops` chứa PR #4, với môi trường
Python của repo đã có sẵn các phụ thuộc.

```powershell
Set-Location C:\Work\agent-ops
.\.venv\Scripts\python.exe -m pytest -q tests/test_codex_callback_replay.py
```

Probe đọc trực tiếp
[`codex-post-model-request.json`](https://github.com/altsun/agent-ops/blob/bcf4129180e3b140be3e41d6aefa12f137bba401/tests/fixtures/codex-post-model-request.json).
Bộ hồi quy
[`test_codex_callback_replay.py`](https://github.com/altsun/agent-ops/blob/bcf4129180e3b140be3e41d6aefa12f137bba401/tests/test_codex_callback_replay.py)
kiểm tra replay của Agent Ops và `event_id` độc lập với HTTP retry trong Codex CLI.

## Phạm vi đã xác minh

Ngày 24/11/2026, Codex CLI 0.167.0 trên Windows đạt cả bốn kịch bản.
`x-client-request-id` giữ nguyên qua HTTP retry và qua hai model attempt
trong cùng lượt. Hai callback của lượt có hai attempt dùng chung `turn_id`.
Trong allowlist đã kiểm tra, callback chỉ có `turn_id` và chưa có ID nối được
với một HTTP request cụ thể. Chưa có bằng chứng để dùng các giá trị này làm
ID riêng cho từng model attempt.

Chạy lại probe với đúng executable CLI trên máy đích. Để xác minh VS Code,
cần một lượt do chính extension khởi tạo trong môi trường cách ly có cấu hình
loopback riêng, rồi ghi lại phiên bản extension, danh tính nguồn
`originator=codex_vscode` và metadata callback đã lọc. Chạy executable đi kèm
extension từ PowerShell vẫn chỉ xác minh bề mặt CLI. VS Code chưa được kiểm
chứng trong lượt này.
