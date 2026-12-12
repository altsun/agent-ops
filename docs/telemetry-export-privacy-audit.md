# Telemetry export privacy audit / Rà quyền đọc tệp telemetry

## English

**Finding.** The CLI event exporter previously created its JSONL file with
ordinary file permissions. In the synthetic Linux test at umask 022, the file
was mode 0644. The logical database exporter used the same default creation
mode. If other local users can traverse the containing directory, they may
be able to read metadata such as project and session IDs. This review used
only synthetic data; it did not establish exposure of real data or credentials.

**Fix.** Create owner-only staging files on POSIX before writing the first
record. The finished export retains those permissions. Publication stays
exclusive: a concurrent destination is not overwritten. The synthetic CLI
export produced mode 0600 after the fix.

**Evidence.** 87 targeted tests and nine subtests passed locally. The
[bounded verifier](../verification/private-exports/README.md) covers permissions
during export and at publication, failure cleanup, the checksum and concurrent
outputs: 28 cases and two rejected negative controls. No real database or
provider was queried. Old exports are unchanged. Windows folder ACLs, other
filesystem access rules and redirected console reports are outside this review.

## Tiếng Việt

**Phát hiện.** Trên Linux với umask 022, bản xuất JSONL giả có quyền 0644.
Tệp sao lưu logic cũng dùng quyền tạo tệp mặc định. Người khác có thể đọc
metadata như ID dự án và phiên nếu họ vào được thư mục chứa tệp. Chưa có bằng
chứng dữ liệu thật hoặc thông tin xác thực bị lộ.

**Bản sửa.** Tệp tạm trên POSIX chỉ cấp quyền cho chủ sở hữu ngay khi tạo.
Tệp hoàn chỉnh giữ nguyên quyền đó và không ghi đè tệp đích đã tồn tại.
Bản xuất CLI giả sau khi sửa có quyền 0600.

**Bằng chứng.** 87 bài test và 9 subtest đạt. [Mã kiểm chứng](../verification/private-exports/)
qua 28 ca và loại hai đối chứng nới quyền. Không gọi cơ sở dữ liệu hay API thật.
Không đổi quyền tệp cũ; trên Windows hãy dùng thư mục riêng có quyền thích hợp.
