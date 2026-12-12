# Central-report error privacy / Bảo vệ thông tin trong lỗi báo cáo

**EN.** The `cost` and `usage` CLI commands now report fixed failure codes
instead of rendering HTTP exception details. A non-success status can report
only its numeric status, transport failure a fixed code, and a malformed
success body a fixed code. Successful JSON objects still go to the same
renderer. Project-name lookup uses the same safe boundary before any output.
Redirects remain disabled.

Run from the repository root with the project installed:

```sh
python verification/report-error-privacy/check.py
python -m pytest tests/test_report_error_privacy.py tests/test_cli.py tests/test_transport.py
```

The bounded checker covers 6,000 combinations of status (100–599), six body
shapes and two reason phrases, checking exact code and success-body behavior.
Two weakened implementations are rejected. Mock-only CLI tests cover both
commands and their HTTP and transport failure paths. This does not inspect
existing logs, production traffic, operating-system logging, or commands other
than `cost` / `usage`. It does not attest that successful response data or
user-selected aliases contain no private data.

**VI.** Hai lệnh `cost` và `usage` chỉ in mã lỗi an toàn, không in chi tiết
ngoại lệ HTTP. Lỗi HTTP có mã trạng thái số, lỗi kết nối và phản hồi không
hợp lệ có mã cố định. Đối tượng JSON thành công vẫn được hiển thị như cũ.
Tra cứu tên project dùng cùng bộ xử lý lỗi trước khi in kết quả.
Không tự đi theo chuyển hướng.

Chạy hai lệnh ở trên sau khi cài dự án. Bộ kiểm chứng duyệt 6.000 tổ hợp
gồm trạng thái 100–599, sáu dạng nội dung và hai thông báo mẫu, rồi bác bỏ
hai đối chứng sai. Regression test kiểm tra cả hai lệnh bằng HTTP giả.
Không kiểm tra log cũ, dữ liệu production, log hệ điều hành hay lệnh khác;
cũng không xác nhận dữ liệu thành công hoặc alias không chứa dữ liệu riêng.
