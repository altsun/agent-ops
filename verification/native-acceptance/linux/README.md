# Linux offline acceptance / Kiểm tra ngoại tuyến trên Linux

Run on Linux with Python 3.12+:

```sh
python verification/native-acceptance/linux/check.py
python verification/native-acceptance/linux/formal.py
uv run pytest tests/test_linux_acceptance.py
```

The existing Ubuntu pytest job runs this lane; no additional job, browser,
provider request, real client, production data, task registration or SQL server
is needed. The launcher feeds four fresh synthetic cases to the current
[AO-001 verifier](../windows/README.md) using a temporary home and scratch folder.
Probe output is a small aggregate receipt, not raw evidence. A missing,
duplicate, mislabeled or native case cannot upgrade a fixture verdict.
The separate offline provider candidate in PR #54 is not a dependency.

**Verification.** The model enumerates 15,000 receipt combinations, including
four-case permutations with duplicates/unrecognized scopes, native or blocked
statuses and mixed origins. It accepts only 24 valid fixture permutations
and rejects two weakened controls. This is a bounded check of the receipt
filter and is not a proof of OS isolation or actual client behavior.
The successful four-case verdict is always `FIXTURE_PASS_NOT_NATIVE`;
`native_attested` stays `false`. Real Linux clients and Windows CLI/VS Code,
reboot/logon, Task Scheduler and PostgreSQL recovery remain unverified.

**Tiếng Việt.** Dùng bốn ca giả trên Linux, không cài hook và không gọi API.
Đạt chỉ có nghĩa bộ kiểm tra xử lý đúng dữ liệu giả, không phải nghiệm thu
Codex hoặc Task Scheduler thật. Kiểm chứng 15.000 trạng thái, chấp nhận đúng
24 hoán vị hợp lệ và loại hai đối chứng cố ý làm yếu điều kiện.
