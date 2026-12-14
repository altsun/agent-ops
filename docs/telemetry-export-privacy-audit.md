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

## Windows follow-up (candidate, native acceptance pending)

Both JSONL writers use the same local Win32 publisher on Windows. It supplies a
protected, current-user-only DACL to `CreateFileW(CREATE_NEW)` and reads back
owner, DACL, attributes and link count by handle before any telemetry is written.
It refuses UNC, non-NTFS, device/stream paths, directory reparse points and
untrusted directory control; it holds directory handles without delete sharing.
It flushes and publishes by a non-replacing handle rename, not a hard link.
Failure cleanup uses the owned handle rather than deleting a pathname. Existing
outputs are never repaired or overwritten. Logical backup requires an explicitly
selected trusted `AGENTOPS_WINDOWS_PYTHON` (absolute `python.exe` path).

This candidate is not yet verified on Windows. The bounded policy/model and
synthetic POSIX regression do not prove native ACL enforcement. Run the native
NTFS [harness](../verification/windows-private-exports/README.md) before merging.
Ordinary distinct local principals are in scope; administrators, SYSTEM,
TrustedInstaller, same-user malware, pre-existing privileged handles, storage
filter drivers, and offline disk access are not. SQLite backup and redirected
stdout are outside this change. No existing ACL is changed by the exporters.

**Tiếng Việt.** Bản vá ứng viên tạo tệp NTFS mới với DACL riêng ngay từ lúc tạo,
kiểm tra lại ACL và số hard link qua handle trước khi ghi, từ chối thư mục không
an toàn và reparse point, công bố bằng rename không ghi đè. Chưa nghiệm thu
Windows thật; không thay đổi ACL dữ liệu cũ, SQLite hay stdout chuyển hướng.
