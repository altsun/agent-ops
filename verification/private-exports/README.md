# Private export publication / Bảo vệ quyền đọc tệp xuất

Run / Chạy: `uv run python verification/private-exports/check.py` (Node 24,
POSIX, no API/database calls after dependency setup).

**Property.** Both staging files and successfully published JSONL outputs have
no group/other mode bits. A failure never publishes partial data, never replaces
a concurrently created output, and removes only the temporary file it owns.
A successful export preserves fixture records and its reported digest.

**Method and result.** The checker enumerates 28 paths through the actual
Python CLI export implementation and TypeScript logical backup script with four
process umasks, read/connection failures, racing output, or success. It probes
temporary-file permissions while each writer is still running. The HTTP
report reader and PostgreSQL client are synthetic local fixtures. Two weakened
file-mode controls must fail. Under umask 022 the previous Python export
produced mode 0644; the corrected export produced 0600.

**Limits.** This is bounded verification of ordinary POSIX file permissions and
publication, not proof about Windows ACLs, mounts with external access policies,
files already exported, or consumers of a terminal's stdout. Outputs still
contain telemetry, so use a private folder even when mode bits are enforced.

**Tiếng Việt.** Kiểm tra 28 ca: tệp tạm và tệp mới không cho nhóm/người khác
đọc theo quyền POSIX. Khi lỗi, không xuất tệp dở hoặc ghi đè tệp có sẵn. Hai
đối chứng nới quyền phải thất bại. Không suy ra quyền Windows hoặc tệp cũ.
