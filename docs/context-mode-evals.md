# Context-mode evals

Bộ eval black-box gọi plugin thật qua MCP stdio, không mock kết quả và không sửa
plugin. Chạy từ repo với Node đáp ứng yêu cầu của phiên bản plugin đang kiểm tra:

```powershell
npm run eval:context-mode -- <thu-muc-plugin-context-mode>
```

Không tự tìm bản plugin mới nhất: truyền đường dẫn rõ ràng để kết quả có thể tái lập.
Runner in JSON gồm phiên bản plugin, từng kết quả, thời gian và tổng số ca pass.
Exit code: `0` khi tất cả pass, `1` khi có lỗi, `2` khi thiếu đường dẫn.

| Ca | Tiêu chí |
| --- | --- |
| tool-contract | Có execute, search, batch, resume |
| execute-exact-answer | Phép cộng trả đúng marker và giá trị |
| execution-error-visible | Exception giữ được thông báo lỗi synthetic |
| invalid-arguments-rejected | Thiếu code bị từ chối |
| batch-recall | Hai lệnh và hai truy vấn trả được cả hai marker |
| large-output-bounded | Khoảng 800k ký tự đầu vào, trả dưới 80k ký tự |
| indexed-output-recall | Search tìm đúng nội dung marker nằm giữa output lớn |
| workspace-isolation | Workspace khác cùng home không tìm thấy nội dung marker |
| resume-empty-session | Resume trả nội dung hợp lệ khi chưa có lịch sử hook |

Các marker đều synthetic, nằm ngoài envelope telemetry sản xuất. Runner dùng
workspace/home/config/cache tạm và chỉ kế thừa biến môi trường cần khởi chạy
process, không kế thừa credentials. Dọn thư mục tạm sau khi dừng server. Không có
lệnh gọi mạng, cài hook hoặc scheduled task; runner không chặn mạng ở cấp OS.

Đây là regression eval chức năng. Ngưỡng output đo ký tự, không phải token hay
chi phí. Chưa đánh giá chất lượng lựa chọn tool của agent, hook trên phiên thật,
khôi phục sau compaction, timeout của code con, hay chống prompt injection.
Không coi một lần chạy pass là bằng chứng plugin sandbox an toàn.

Validation local: Node 26.13.0, context-mode 2.1.6. Chạy thực tế cả 9 ca qua MCP.
