# agent-ops — Đặc tả triển khai cho Codex

> **Phiên bản tài liệu:** 1.0  
> **Ngày lập và kiểm tra tài liệu nhà cung cấp:** 2026-11-08  
> **Phạm vi:** cá nhân, nhiều Git repository, nhiều máy tính.  
> **Trạng thái:** đặc tả để triển khai; không phải mô tả một hệ thống đã chạy.  
> **Ưu tiên bắt buộc:** quản lý cấu hình agents **và đo usage/cost tự động ngay trong MVP**.

---

## 0. Chỉ dẫn dành cho Codex thực hiện

Hãy xây dựng repository `agent-ops` theo tài liệu này, không chỉ tạo skeleton hoặc viết thêm một bản kế hoạch.

### 0.1. Cách làm việc

1. Đọc toàn bộ đặc tả, kiểm tra repository hiện tại và hướng dẫn `AGENTS.md` đang có.
2. Tạo `IMPLEMENTATION_PLAN.md`, chia công việc theo các milestone ở mục 22, rồi bắt đầu triển khai.
3. Hoàn thiện từng luồng chạy được từ đầu đến cuối; viết tests cùng với implementation.
4. Giữ đúng các quyết định đã chốt. Không tự thay Neon bằng Supabase, không chuyển thu thập usage thành thao tác thủ công, không bỏ cost khỏi MVP.
5. Với chi tiết nhỏ chưa chốt, chọn giải pháp đơn giản nhất phù hợp các invariant; ghi quyết định vào `docs/decisions/`.
6. Kiểm tra tài liệu chính thức và phiên bản công cụ thực tế trước khi tích hợp. Không suy đoán payload hooks, model ID, bảng giá, trạng thái tài khoản hoặc quyền truy cập.
7. Không tự deploy vào production, tạo tài nguyên trả phí, đổi billing, cài hook toàn máy hoặc đăng ký scheduled task trên máy thật nếu chưa được cho phép. Có thể tạo code, script, cấu hình mẫu và tests sandbox.
8. Khi thiếu credentials, tiếp tục hoàn thiện bản chạy local và tests. Ghi rõ bước triển khai cloud nào chưa chạy; không giả vờ deploy thành công.
9. Không sử dụng dữ liệu giả trong báo cáo thật. Fixtures phải được đánh dấu rõ và không được tự động import vào production.
10. Kết thúc mỗi milestone bằng: file đã thay đổi, tests thực sự đã chạy, kết quả, giới hạn và milestone tiếp theo.

**Thứ tự ưu tiên khi có mâu thuẫn:** yêu cầu người dùng > invariant dữ liệu/bảo mật trong tài liệu > quyết định kiến trúc đã chốt > ví dụ minh họa.

Tất cả lệnh `agentops ...` bên dưới là **CLI cần được xây dựng**, không phải công cụ được giả định đã tồn tại. Giá trị ngân sách, UUID, model và token trong ví dụ là dữ liệu minh họa.

### 0.2. Điều kiện không được đánh đổi

- Không mất dữ liệu đã ghi bền vững chỉ vì mạng lỗi hoặc process sync bị dừng.
- Không tính thêm cost khi gửi lại cùng event.
- Không biến số liệu thiếu thành `0`.
- Không gọi chi phí API ước tính là tiền thực trả của subscription.
- Không đưa prompt, response, code, API keys hoặc đường dẫn cá nhân lên cloud theo mặc định.
- Không để lỗi telemetry ngăn người dùng tiếp tục coding.
- Không ghi đè cấu hình hoặc hướng dẫn thủ công của project.
- Không tuyên bố thu thập đầy đủ nếu chưa kiểm chứng phiên bản Codex và nguồn usage.

---

## 1. Bối cảnh và mục tiêu

Người dùng sử dụng AI coding agents cho nhiều project cá nhân, ưu tiên Codex trong VS Code; thường viết tính năng liên quan đến nhiều file. Có nhu cầu dùng nhiều máy và xem usage/cost tập trung.

Các quyết định đã được người dùng xác nhận:

| Hạng mục | Quyết định |
|---|---|
| Repository | `agent-ops` |
| Đối tượng | Một cá nhân, nhiều project, nhiều máy |
| Cấu hình dùng chung | Skills, rules, context, prompts, profiles, model policies |
| Agent đầu tiên | Codex; ưu tiên kiểm chứng VS Code |
| Cost management | Có ngay trong MVP |
| Thu thập | Tự động bằng hooks; không cần gõ lệnh collect hằng ngày |
| Buffer trên máy | SQLite local, mỗi máy một file riêng |
| Dữ liệu tập trung | Neon PostgreSQL |
| Đường truyền | HTTPS qua một ingestion API nhỏ |
| Báo cáo ban đầu | CLI và export JSON/CSV |
| Hướng triển khai | Đơn giản, có thể kiểm thử, không dựng platform nhiều người dùng |

### 1.1. Thành công trông như thế nào?

Sau khi cài đặt một lần trên mỗi máy và đăng ký từng project:

- Người dùng mở Codex như bình thường, không phải chạy wrapper để bắt đầu mỗi phiên.
- Usage có sẵn từ nguồn được hỗ trợ được ghi tự động.
- Mất mạng không làm mất các event đã được ghi bền vững.
- Dữ liệu từ hai máy xuất hiện trong cùng báo cáo và cùng project ID.
- Có thể xem model nào, project nào và máy nào tiêu thụ nhiều nhất.
- Phân biệt được số liệu đã biết, chưa có giá, thiếu token và chưa đồng bộ.
- Có thể đối chiếu usage với phiên bản cấu hình agent đã phân phối.

### 1.2. Không nằm trong MVP

Không xây web dashboard, vector database, agent orchestration, multi-tenant SaaS, billing cho khách hàng, hệ thống RBAC tổng quát hoặc tự động chuyển model trong Codex VS Code.

Không cam kết đọc được hạn mức subscription còn lại, workspace credits hoặc hóa đơn nếu không có nguồn dữ liệu được hỗ trợ và quyền phù hợp.

Không triển khai collector đầy đủ cho Claude/Cursor trong MVP; chỉ giữ interface mở rộng, không tạo adapter giả rồi báo hỗ trợ.

---

## 2. Kiến trúc đã chốt

```text
                     Git repository: agent-ops
                  catalog + schemas + CLI + API
                              |
                   config distribution, pinned
                    /                         \
          Project A trên PC             Project B trên laptop
          .agentops.yaml                .agentops.yaml
          .agentops.lock                .agentops.lock
          AGENTS.md                     AGENTS.md
          .agents/skills/               .agents/skills/

          Codex hooks                    Codex hooks
               |                              |
       sanitize + capture             sanitize + capture
               |                              |
      SQLite outbox local            SQLite outbox local
       + emergency spool              + emergency spool
               |                              |
      scheduled sync worker         scheduled sync worker
               \                              /
                \---- HTTPS authenticated ---/
                              |
                 Cloudflare Worker, TypeScript
                   validate + ingest + reports
                              |
                       Neon PostgreSQL
                 append-only events + cost views
                              |
              agentops cost / report / budget status
```

### 2.1. Trách nhiệm từng lớp

**Git repository:** nguồn chuẩn cho cấu hình và code, không phải kho dữ liệu usage.

**Project repository:** sở hữu business context, kiến trúc riêng, project ID và cấu hình đã ghim.

**Hook receiver:** nhận JSON, lấy các trường cho phép, ghi local và thoát. Không gọi Neon, không tính tiền, không gửi network request.

**Sync worker local:** đọc hàng đợi, gửi batch, retry, xác nhận và dọn dữ liệu đã ACK theo retention.

**Ingestion API:** xác thực thiết bị, kiểm tra schema, chống trùng và commit dữ liệu vào PostgreSQL trước khi ACK.

**PostgreSQL:** nguồn chuẩn cho usage tập trung và phép tính cost chính thức của `agent-ops`.

**Report CLI:** đọc dữ liệu tập trung; chế độ offline chỉ hiển thị dữ liệu local và phải ghi rõ phạm vi.

### 2.2. Stack mặc định

| Thành phần | Lựa chọn |
|---|---|
| Client CLI | Python 3.12+, Typer |
| Config validation | Pydantic; YAML safe loader |
| HTTP client | httpx |
| Local paths | platformdirs; không hardcode đường dẫn Linux |
| Client secret storage | OS keyring; fallback phải bật rõ ràng |
| Local data | `sqlite3` + migrations |
| API | TypeScript + Cloudflare Workers; router nhẹ |
| Neon access | `@neondatabase/serverless`, HTTP |
| Cloud migrations | SQL có version; script migrate riêng |
| Cost arithmetic | PostgreSQL `NUMERIC`, không dùng float |
| Contract | JSON Schema làm nguồn chuẩn |
| Python tooling | uv, pytest, Ruff, type checking |
| TypeScript tooling | npm, TypeScript strict, Vitest, Wrangler |
| Development database | PostgreSQL local qua Docker Compose |
| Version locking | `uv.lock`, `package-lock.json`, versioned SQL migrations |

Chấp nhận hai runtime: Python cho desktop client, TypeScript cho Worker. Máy chỉ dùng client không cần cài Node.js. Không thêm một backend Python thứ hai cho cùng API.

Neon driver hỗ trợ HTTP và transaction không tương tác; thiết kế ingest phải phù hợp cơ chế này. Không giả định callback transaction có thể `await` tùy ý qua nhiều round-trip. [S04]

---

## 3. Sự thật tích hợp và những gì còn phải kiểm chứng

### 3.1. Codex

Tài liệu chính thức có `PostModelRequest`; `token_usage` có thể `null`. Hooks có quy trình review/trust. Vì vậy, collector phải kiểm tra khả năng thực tế, không chỉ kiểm tra file cấu hình đã tồn tại. [S01]

MVP cần:

- `SessionStart`: gắn project và snapshot cấu hình.
- `PostModelRequest`: nguồn ưu tiên cho usage theo attempt.
- `Stop`, `SessionEnd`: trạng thái phiên; **không cộng thêm token tổng**.
- `Interrupt`: trạng thái gián đoạn, không đồng nghĩa usage bằng 0.

Đây là phân công của `agent-ops`; mọi event không được hỗ trợ trên phiên bản thực tế phải được bỏ qua an toàn và hiện trạng thái `unsupported`.

**Release gate:** lập compatibility report cho Codex VS Code và Codex CLI riêng. Việc máy có CLI hỗ trợ hooks không chứng minh extension đang dùng cùng phiên bản hoặc cùng môi trường.

Không giả định `request_id`, `attempt_id`, trường reasoning effort hoặc cấu trúc chi tiết bên trong `token_usage` luôn có mặt. Lấy schema đúng phiên bản, capture mẫu đã loại dữ liệu nhạy cảm, viết fixture rồi mới map.

### 3.2. Native configuration

Output của adapter Codex: `AGENTS.md` và `.agents/skills/<skill-name>/SKILL.md`. Đọc quy tắc phân cấp của `AGENTS.md`; không coi đường dẫn hoặc thứ tự do `agent-ops` đặt ra là cơ chế override native của Codex. [S02][S03]

### 3.3. Neon và giới hạn miễn phí

Tại ngày kiểm tra, trang pricing công bố Free có 100 projects, 100 CU-hours/project/tháng, 1 GB/project; FAQ trên cùng trang nêu tổng storage 20 GB. **Không phải vô hạn.** [S05]

Thiết kế chỉ cần **một Neon project cho dữ liệu production**; các Git repositories được phân biệt bằng `project_id`. Có thể dùng tài nguyên dev riêng khi cần, nhưng không tạo database cho mỗi repository.

Không hardcode quota vào logic. Ghi ngày kiểm tra trong tài liệu vận hành và kiểm tra lại trước deploy.

### 3.4. Điểm giới hạn phải thể hiện trong sản phẩm

- Hook không được gọi thì hệ thống không thể tự biết chính xác bao nhiêu request đã bị bỏ lỡ.
- Không có token hoặc giá tương thích thì cost phải `unknown`/`unpriced`.
- Không có định danh attempt chuẩn thì chỉ bảo đảm idempotency khi vận chuyển, không bảo đảm chống mọi trường hợp provider phát event lặp.
- Event sau thời điểm cài đặt mới có thể quan sát tự động. Dữ liệu cũ chỉ phục hồi nếu tồn tại nguồn đủ tin cậy.
- Cấu hình đã phân phối không chứng minh agent thực sự đã đọc hay gọi mọi skill.
- Thu thập local không mặc nhiên bao phủ Codex cloud tasks, remote containers hoặc WSL chạy ở môi trường khác.

---

## 4. Phạm vi MVP và thứ tự ưu tiên

| Ưu tiên | Bắt buộc hoàn thành |
|---|---|
| P0 | Event contract, local capture/outbox, Neon schema, API ingest, idempotency |
| P0 | Codex hook adapter được kiểm chứng; automatic sync trên Windows |
| P0 | Tổng hợp đa máy; token reporting; versioned pricing; cost estimation |
| P0 | Phân biệt API estimate, API-equivalent và actual expense |
| P0 | Config distribution, project identity, lockfile, drift protection |
| P0 | Privacy, credential handling, backup/export, integration tests |
| P1 trong MVP | Soft budgets, data-quality report, JSON/CSV export |
| Sau MVP | Web UI, collectors khác, outcome analytics nâng cao, quota integration |

Các milestone là thứ tự xây dựng, không phải lý do để trì hoãn cost management sang một phiên bản sau MVP.

---

## 5. Cấu trúc repository

```text
agent-ops/
├── README.md
├── AGENTS.md
├── IMPLEMENTATION_PLAN.md
├── pyproject.toml
├── uv.lock
├── package.json                    # scripts chung cho tooling API
├── package-lock.json
├── .gitignore
├── .env.example                    # placeholder, không chứa secrets
│
├── catalog/
│   ├── agents/                     # role guides; chưa tự động là subagents
│   ├── skills/
│   │   ├── implement-feature/SKILL.md
│   │   ├── fix-bug/SKILL.md
│   │   ├── code-review/SKILL.md
│   │   └── write-tests/SKILL.md
│   ├── rules/
│   │   ├── core/
│   │   └── stacks/
│   ├── context/                    # chỉ sở thích/quy ước dùng chung
│   ├── prompts/
│   └── profiles/
│
├── config/
│   ├── defaults.yaml
│   ├── model-policies.yaml
│   ├── pricing.example.yaml        # không tự seed giá giả vào production
│   └── budgets.example.yaml
│
├── schemas/
│   ├── telemetry-event.v1.schema.json
│   ├── ingest-request.v1.schema.json
│   ├── ingest-response.v1.schema.json
│   ├── pricing-import.v1.schema.json
│   └── expense-import.v1.schema.json
│
├── src/agentops/
│   ├── cli.py
│   ├── config/
│   ├── catalog/                    # resolver, renderer, lockfile, drift
│   ├── adapters/codex/             # hook installer + payload mapping
│   ├── capture/                    # minimal imports, no network
│   ├── storage/                    # SQLite + spool + local migrations
│   ├── sync/                       # transport, leases, retry, ACK
│   ├── scheduler/                  # Windows first
│   ├── reporting/
│   ├── credentials/
│   └── diagnostics/
│
├── services/api/
│   ├── package.json
│   ├── wrangler.jsonc
│   ├── tsconfig.json
│   ├── src/
│   │   ├── index.ts
│   │   ├── auth/
│   │   ├── routes/
│   │   ├── validation/
│   │   └── database/
│   └── tests/
│
├── db/
│   ├── migrations/
│   ├── queries/
│   └── tests/
├── scripts/                        # schema build, migrations, admin setup
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── e2e/
│   └── fixtures/
│       ├── codex/
│       └── pricing/
├── deploy/
│   ├── compose.yaml
│   └── README.md
├── docs/
│   ├── architecture.md
│   ├── compatibility.md
│   ├── security.md
│   ├── operations.md
│   ├── data-dictionary.md
│   └── decisions/
└── .github/workflows/
    └── ci.yml
```

Không tạo một cây `cost/` chứa Python code cạnh `src/agentops/`. Logic client chỉ có một vị trí. Công thức tính cost chính thức nằm trong SQL phía server; client không duy trì một công thức thứ hai dễ lệch.

---

## 6. Cấu hình, nhận diện project và phân phối

### 6.1. Manifest project

File `.agentops.yaml` được commit cùng project. UUID sinh đúng một lần khi khởi tạo; giữ nguyên khi clone sang máy khác.

```yaml
schema_version: 1

project:
  id: "eb31aa79-d251-49ce-bf64-a265565a4dd7"
  slug: "ecommerce-api"

catalog:
  ref: "v0.1.0"                  # tag được resolve thành commit SHA trong lockfile
  profile: "backend-python"

agents:
  enabled:
    - codex

rules:
  include:
    - core/coding
    - core/security
    - core/git
    - stacks/python

skills:
  include:
    - implement-feature
    - fix-bug
    - code-review
    - write-tests

context:
  project_files:
    - docs/ai-context.md

telemetry:
  enabled: true
  billing_mode: "chatgpt_subscription"
  billing_mode_source: "user_config"
  account_alias: "personal-codex"

sync:
  mode: "copy"
  instruction_mode: "managed_section"
```

Các giá trị `billing_mode` khác: `api_metered`, `unknown`. Không đọc hoặc upload file đăng nhập Codex để suy đoán cách billing.

Manifest project **không được** đổi API endpoint, credentials, scheduler, executable hook hoặc thiết lập bảo mật của máy. Các khóa đó chỉ thuộc cấu hình local tin cậy.

`project_files` là đường dẫn tài liệu để agent tham khảo; không tự nhét toàn bộ tài liệu vào `AGENTS.md`, không upload nội dung vào telemetry.

### 6.2. Project ID và device ID

- `project_id`: UUID được commit, không lấy path, basename hoặc URL Git remote làm khóa chính.
- Hai clone cùng project trên hai máy dùng cùng `project_id`.
- Fork độc lập có thể tạo ID mới bằng thao tác rõ ràng; không tự gộp theo tên.
- `device_id`: UUID sinh trên từng installation, lưu ngoài Git.
- Windows và WSL được coi là hai execution environments nếu cùng cài collector; không cùng ghi một SQLite file.
- Không dùng hardware fingerprint, MAC address hoặc username làm định danh.
- Session được nhận diện trong phạm vi provider + device + native session ID. Có thể nhóm các session qua máy sau này, nhưng không tự gộp token dựa vào tên giống nhau.

### 6.3. Manifest không có hoặc bị lỗi

Global hook chỉ thu thập project đã đăng ký theo mặc định.

Nếu không tìm được manifest hợp lệ: bỏ qua telemetry của project đó, ghi diagnostic code local, không làm agent lỗi. `agentops doctor` hiển thị nguyên nhân.

Duyệt từ `cwd` lên project root; không thực thi lệnh từ manifest. Dùng Git bằng argument list an toàn nếu cần tìm root; không ghép shell string từ path.

### 6.4. Resolve và lockfile

Thứ tự merge do `agent-ops` quy định:

`catalog defaults → profile → manifest project → local overrides được cho phép`

Quy tắc:

- Scalar: lớp sau ghi đè lớp trước.
- Danh sách rules/skills: hợp nhất theo ID và thứ tự ổn định; removal dùng `exclude` rõ ràng.
- Khóa không biết hoặc profile không tồn tại: validation error.
- Local overrides không được bí mật tắt privacy hoặc thay nguồn catalog.
- Chỉ hỗ trợ một catalog source tin cậy trong MVP; local config chỉ ra checkout/cache của `agent-ops`.
- Sync dùng commit trong lockfile; không tự pull `main` mỗi lần agent bắt đầu.
- Catalog dirty không được đồng bộ mặc định. `--allow-dirty` phải tạo content hash và đánh dấu unreproducible.

Lockfile tối thiểu:

```json
{
  "schema_version": 1,
  "catalog_commit": "<resolved-full-git-commit>",
  "profile": "backend-python",
  "config_revision": "sha256:<resolved-config-and-content-hash>",
  "renderer_version": "0.1.0",
  "managed_outputs": [
    {
      "path": "AGENTS.md",
      "mode": "section",
      "content_hash": "sha256:<managed-section-hash>"
    }
  ],
  "skills": [
    {
      "name": "implement-feature",
      "content_hash": "sha256:<all-distributed-skill-files-hash>"
    }
  ]
}
```

Hash tính trên nội dung canonical, đường dẫn tương đối và thứ tự xác định; không chứa timestamp hoặc absolute path. Thay đổi thực sự nội dung mới làm đổi `config_revision`.

### 6.5. Bảo vệ nội dung thủ công

Marker do `agent-ops` sở hữu:

```markdown
<!-- agentops:begin -->
Nội dung được sinh; chỉnh nguồn trong catalog, không sửa vùng này.
<!-- agentops:end -->
```

Trước khi ghi, so hash vùng hiện tại với hash đã lưu lần sync trước. Nếu khác, báo conflict, không tự ghi đè. Giữ nguyên mọi nội dung ngoài marker.

Không có marker hoặc lockfile lần đầu: hiển thị diff và yêu cầu adopt rõ ràng qua CLI, không tự nhận sở hữu file.

Chỉ xóa file cũ khi lockfile chứng minh file do tool tạo và nội dung chưa bị người dùng thay đổi. Luôn có `--dry-run`; ghi file atomic; ngăn path traversal và symlink thoát khỏi project root.

### 6.6. Nội dung catalog ban đầu

Tạo bốn skills ngắn, có trigger rõ và có bước kiểm thử: implement-feature, fix-bug, code-review, write-tests.

Rules core tập trung vào: đọc code liên quan trước khi sửa, không refactor ngoài phạm vi, bảo vệ secrets, không đổi public API ngầm, test thay đổi và báo test chưa chạy.

Role guides trong `catalog/agents/` chỉ là tài liệu vai trò. Không quảng cáo khả năng subagent native nếu chưa có adapter và tests.

Không pin model cụ thể bên trong skill. Model policies dùng nhãn như `economy`, `balanced`, `deep`; mapping phải được người dùng cấu hình hoặc xác minh. Đây là gợi ý, chưa tự điều khiển model/effort của extension.

---

## 7. Thu thập tự động bằng Codex hooks

### 7.1. Quy trình cài một lần

`agentops hooks install --provider codex` cần:

1. Xác định đúng Codex home/config layer của execution environment.
2. Kiểm tra cấu hình hiện có và phiên bản có thể xác định được.
3. Sinh diff, tạo backup local, merge chỉ các handler thuộc `agent-ops`.
4. Dùng đường dẫn tuyệt đối đến entrypoint đã cài; xử lý khoảng trắng và quoting Windows.
5. Không tự ghi trust state hoặc giả mạo thao tác chấp thuận của người dùng.
6. Hướng dẫn review hook trong giao diện được hỗ trợ; chạy smoke check sau khi người dùng chấp thuận.
7. Không tự thêm cùng receiver vào cả global và project scope.

Tách entrypoint nhẹ `agentops-capture` khỏi CLI chính để tránh import Typer/reporting/network stack mỗi lần hook chạy. Entry point này vẫn thuộc cùng package Python.

### 7.2. Cấu hình minh họa, không copy mù

Adapter sinh cấu hình đúng platform và phiên bản đã kiểm chứng. Ví dụ dưới đây chỉ mô tả một handler:

```json
{
  "hooks": {
    "PostModelRequest": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "\"<absolute-path-to-agentops-capture>\" codex",
            "timeout": 2
          }
        ]
      }
    ]
  }
}
```

Đọc payload từ stdin, không đưa prompt, token bí mật hoặc JSON lớn lên command line. Không dùng `uv run` nếu việc đó có thể resolve/download dependencies mỗi khi nhận event.

Các lifecycle handlers dùng cùng receiver để phân biệt qua tên sự kiện. Chỉ đăng ký event mà compatibility probe xác nhận hỗ trợ.

**Không dùng Git hooks làm nguồn token. Không dùng `Stop` làm tín hiệu chắc chắn session đã kết thúc.**

### 7.3. Capture path

```text
read bounded stdin
  -> parse JSON
  -> identify event + trusted local configuration
  -> project lookup
  -> provider-version-aware normalization
  -> strict allowlist / privacy filter
  -> generate event_id once
  -> SQLite transaction
  -> on storage contention: emergency spool using the SAME event_id
  -> exit 0, stdout empty
```

Yêu cầu:

- Mục tiêu thiết kế p95 dưới 250 ms trên máy tham chiếu sau khi cài; phải benchmark thay vì khẳng định đã đạt.
- Timeout của receiver có giới hạn; không chờ cloud.
- Không emit text vào model context; diagnostics nằm trong log local đã redaction.
- Lỗi telemetry phải fail-open đối với agent. CLI cấu hình và `doctor` vẫn trả exit code lỗi để người dùng sửa được.
- Giới hạn stdin trước khi parse, ví dụ 1 MiB; payload vượt ngưỡng bị bỏ qua kèm diagnostic. Đây là giới hạn của app, không phải giới hạn nhà cung cấp.
- Không lưu nguyên trường `error` từ provider: nó có thể chứa dữ liệu nhạy cảm. Chỉ lưu error category đã map.
- Các giá trị không có hoặc không hiểu phải để `null` và đánh dấu chất lượng dữ liệu.

### 7.4. Compatibility probe và fixtures

Ghi `docs/compatibility.md` với:

| Trường | Ý nghĩa |
|---|---|
| Surface | VS Code extension / CLI / WSL / remote |
| Version | Phiên bản quan sát được, không suy đoán |
| Hook capability | supported / unsupported / unverified |
| Trust status | verified / pending / unknown |
| Token mapping | Các trường được xác nhận |
| Attempt identity | Có hay không ID riêng từng attempt |
| Billing mode | Cách xác định: cấu hình người dùng hoặc nguồn đã xác minh |
| Tested at | Ngày kiểm tra |
| Fixture | File mẫu đã làm sạch và checksum |

Unit fixture tổng hợp chỉ chứng minh parser hoạt động với fixture đó. Chỉ đánh dấu `verified` sau smoke test trên đúng surface.

Nếu chưa có Codex thật trong môi trường triển khai, vẫn hoàn thiện adapter theo contract được tài liệu hóa, nhưng compatibility report phải là `unverified`, không được báo native integration đã nghiệm thu.

### 7.5. Fallback

Thứ tự:

1. Native hooks có usage.
2. Collector local transcript/log được bật rõ ràng, version-pinned, có fixtures.
3. Import file usage chuẩn hóa làm công cụ khôi phục.

Chỉ cần interface và trạng thái fallback rõ trong MVP; **không cần xây parser log phỏng đoán** nếu native hook đã đủ.

Nếu phiên bản thực tế không hỗ trợ hook cần thiết, ưu tiên hướng dẫn nâng cấp được người dùng chấp thuận hoặc triển khai fallback đã kiểm chứng. Không âm thầm chuyển thành manual-only rồi gọi MVP hoàn thành.

Không tự scan toàn bộ home hoặc mọi transcript của người dùng.

---

## 8. Event contract và ngữ nghĩa token

### 8.1. Một schema chuẩn

`schemas/telemetry-event.v1.schema.json` là nguồn chuẩn cho wire format.

- Python dùng validator theo JSON Schema.
- TypeScript dùng validator được compile trước build; không runtime-generate code trong Worker.
- Type definitions có thể sinh từ schema; CI kiểm tra drift.
- Root và các object chính dùng `additionalProperties: false`.
- Tách phần parse provider linh hoạt khỏi contract chuẩn hóa chặt chẽ.
- Version schema nguyên, API version trong URL.
- Token counts là integer không âm, tối đa `2^53 - 1` trên wire để tránh sai số JavaScript.
- Số tiền trong API luôn là **decimal string**, không phải JSON float.

Pydantic có thể dùng cho config và DTO nội bộ, nhưng không được trở thành một contract wire độc lập khác.

### 8.2. Ví dụ canonical event

Đây là format nội bộ **do agent-ops thiết kế**, không phải payload native của Codex:

```json
{
  "schema_version": 1,
  "event_id": "1a90db91-0fb0-4908-8b29-57238bfeb714",
  "event_kind": "model.request.finished",
  "device_id": "54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c",
  "project_id": "eb31aa79-d251-49ce-bf64-a265565a4dd7",
  "project_slug": "ecommerce-api",
  "agent_provider": "codex",
  "model_provider": "openai",
  "account_alias": "personal-codex",
  "native_session_id": "example-session",
  "native_turn_id": "example-turn",
  "native_agent_id": null,
  "native_attempt_id": null,
  "source_record_id": null,
  "source": "codex_native_hook",
  "adapter_version": "0.1.0",
  "agent_version": null,
  "model": "example-model-not-a-real-price-mapping",
  "observed_effort": null,
  "billing_mode": "chatgpt_subscription",
  "billing_mode_source": "user_config",
  "status": "completed",
  "occurred_at": "2026-11-08T06:43:00Z",
  "captured_at": "2026-11-08T06:43:00Z",
  "time_source": "capture_clock",
  "usage": {
    "semantics": "attempt_delta",
    "input_tokens": 12000,
    "cached_input_tokens": 8000,
    "output_tokens": 2500,
    "reasoning_output_tokens": null,
    "quality": "reported"
  },
  "config_revision": "sha256:example-not-a-production-hash",
  "task_id": null
}
```

Các lifecycle events dùng cùng envelope nhưng `usage: null`; những trường không áp dụng có thể `null` theo schema.

`event_id` dùng UUID v4 sinh một lần tại capture. Không yêu cầu UUID v7 hoặc dependency riêng chỉ để tạo ID.

### 8.3. Data dictionary quan trọng

| Trường | Quy tắc |
|---|---|
| `device_id` | Server đối chiếu credentials; body không được giả danh thiết bị khác |
| `project_id` | UUID từ manifest; không chứa đường dẫn |
| `native_session_id` | Giữ nguyên định danh nhà cung cấp khi có |
| `native_turn_id` | Không dùng làm ID duy nhất cho một model request |
| `native_agent_id` | Dùng tách subagent nếu nguồn hỗ trợ |
| `native_attempt_id` | Chỉ ghi nếu nguồn thực sự cung cấp và ngữ nghĩa đã xác minh |
| `source_record_id` | ID replay/import ổn định nếu có; không bịa từ số token |
| `model` | Model quan sát được; không thay bằng model mặc định khi thiếu |
| `observed_effort` | Effort thực sự quan sát; khác với effort gợi ý trong profile |
| `status` | `completed`, `failed`, `cancelled`, `unknown` |
| `occurred_at` | Thời điểm nguồn cung cấp, hoặc capture clock có đánh dấu |
| `captured_at` | Clock local khi capture |
| `received_at` | Server tự thêm, client không được gửi |
| `usage.quality` | `reported`, `derived`, `unavailable`, `invalid` |
| `config_revision` | Hash cấu hình được phân phối; không chứng minh skill đã chạy |
| `task_id` | Optional; không suy ra từ commit hoặc số phiên |

### 8.4. Invariants chuẩn hóa

Canonical `input_tokens` là tổng input; `cached_input_tokens` là phần nằm trong tổng đó. Canonical `output_tokens` là tổng output; reasoning là phần con khi adapter xác nhận ngữ nghĩa.

Do đó:

```text
0 <= cached_input_tokens <= input_tokens
0 <= reasoning_output_tokens <= output_tokens
```

Chỉ áp dụng bất đẳng thức khi cả hai vế có dữ liệu. Adapter không map được ngữ nghĩa thì đánh dấu không đủ dữ liệu, không ép bằng `max(..., 0)` để che lỗi.

Một số API OpenAI tính reasoning vào output usage; không cộng reasoning thêm lần nữa vào output cost. Adapter phải căn cứ nguồn cụ thể, không khái quát cho mọi nhà cung cấp. [S09]

Không dùng đếm token từ prompt/response để thay thế usage nhà cung cấp mà vẫn gắn nhãn `reported`.

### 8.5. Delta, cumulative và số liệu thiếu

Native attempt usage đã được xác minh là delta được lưu trực tiếp. `Stop` hoặc session summary không cộng thêm vào delta.

Nếu fallback chỉ có cumulative:

- Giữ checkpoint riêng theo provider, device, native session, subagent, counter epoch và loại counter.
- Chỉ lấy delta từ baseline hợp lệ.
- Snapshot đầu tiên không được tự biến thành toàn bộ usage mới nếu chưa biết điểm bắt đầu.
- Counter giảm hoặc reset: tạo epoch/diagnostic, không sinh delta âm.
- Snapshot đến sai thứ tự: reconciliation, không trừ theo thứ tự nhận bừa bãi.
- Không quy toàn bộ delta cho model hiện tại khi cumulative có thể trải qua nhiều model.
- Delta suy ra phải mang nhãn `derived`.

Nếu cached count thiếu và giá cache khác giá input thường, total cost không được coi là chính xác. MVP có thể để unpriced; phương án upper-bound cần loại metric riêng, không lẫn estimate chuẩn.

Nếu reasoning detail thiếu nhưng tổng output đã có và được xác minh, vẫn có thể tính tổng output cost; không cần bịa reasoning count.

### 8.6. Failed attempts, retries và subagents

Một attempt thất bại vẫn có thể báo usage; giữ usage đó. Không tự gán `0` cho failed/cancelled.

Một turn có thể chứa nhiều attempt, kể cả retry; không đặt unique key trên `session_id + turn_id`.

Không cộng đồng thời tổng của parent và usage của child nếu nguồn tổng đã bao gồm child. Khi chưa xác minh phạm vi, báo coverage hạn chế hoặc tắt loại tổng, không đoán.

---

## 9. SQLite outbox, spool và vòng đời local

### 9.1. File local không thuộc Git

Dùng platformdirs để xác định config/data/cache/log directories. Ví dụ logic:

```text
agentops-config/
  config.yaml

agentops-data/
  identity.json
  events.db
  emergency-spool/
  hook-backups/
  report-cache/
  logs/
```

Actual path do platformdirs quyết định. Trên Windows, tránh thư mục user profile bị đồng bộ cloud nếu có thể phát hiện.

Không đồng bộ file SQLite đang hoạt động bằng Git, OneDrive, Dropbox hoặc ổ mạng. WAL yêu cầu các process dùng chung database ở cùng host; không phải cơ chế đồng bộ nhiều máy. [S07]

### 9.2. Local schema tối thiểu

```sql
CREATE TABLE outbox (
    event_id TEXT PRIMARY KEY,
    payload_json TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending'
        CHECK (state IN ('pending', 'inflight', 'acked', 'quarantined')),
    created_at TEXT NOT NULL,
    next_attempt_at TEXT NOT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    lease_owner TEXT,
    lease_expires_at TEXT,
    acked_at TEXT,
    last_error_code TEXT
);

CREATE INDEX outbox_delivery_idx
    ON outbox(state, next_attempt_at, created_at);

CREATE TABLE local_sessions (
    session_key TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    native_session_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    usage_source TEXT NOT NULL,
    config_revision TEXT,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL
);

CREATE TABLE collector_checkpoints (
    collector_key TEXT PRIMARY KEY,
    state_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE local_diagnostics (
    diagnostic_id TEXT PRIMARY KEY,
    code TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    safe_details_json TEXT NOT NULL
);
```

Cần schema migration version riêng; cấu trúc trên là contract tối thiểu, không phải toàn bộ migration cuối cùng.

### 9.3. Durability và concurrency

- Giao dịch ngắn; không giữ transaction trong lúc gọi network.
- `foreign_keys=ON`; dùng `synchronous=FULL` khi chọn durability mặc định.
- WAL chỉ bật khi SQLite runtime phù hợp; kiểm tra `sqlite3.sqlite_version`, không chỉ phiên bản Python.
- Tài liệu SQLite đã ghi nhận WAL-reset bug và các bản vá. Yêu cầu runtime patched theo compatibility allowlist; không coi mọi bản Python 3.12+ đều tự có SQLite mới. [S07]
- `busy_timeout` ngắn cho capture; vượt ngưỡng thì chuyển sang spool.
- Worker dùng lease để tránh hai tiến trình sync lấy cùng batch; lease hết hạn sau crash phải được khôi phục.
- Unacked events không có TTL tự xóa.
- Không chạy `VACUUM` hoặc migrations nặng trong hook.
- `doctor` phải phát hiện local schema lỗi, backlog, disk pressure, SQLite version và trạng thái scheduler.

Nếu runtime chưa đủ điều kiện WAL, có thể dùng rollback journal với tests concurrency tương ứng, hoặc hướng dẫn nâng runtime. Không bỏ qua cảnh báo.

### 9.4. Emergency spool

Mỗi event một file JSON sanitized, tên UUID. Ghi vào temporary file trong cùng thư mục, flush/fsync khi được hỗ trợ, rồi atomic rename.

Worker import spool bằng `INSERT ... ON CONFLICT DO NOTHING`, sau khi local transaction thành công mới xóa file. SQLite/spool dùng cùng `event_id`, kể cả trường hợp kết quả commit ban đầu chưa chắc chắn.

Nếu cả SQLite và spool đều không ghi được, không hứa không mất dữ liệu: ghi diagnostic tối giản nếu còn khả năng, fail-open và hiện cảnh báo trong lần `doctor/status` tiếp theo. Không ghi prompt hoặc payload gốc vào stderr.

### 9.5. Retention local

Mặc định thiết kế:

- ACKed events: giữ 30 ngày.
- Unacked/quarantined: không tự xóa; cần can thiệp rõ ràng.
- Sanitized diagnostic logs: 14 ngày, có giới hạn kích thước.
- Quá ngưỡng disk/backlog: cảnh báo, không âm thầm drop event.
- Cleanup chỉ chạy từ worker/maintenance, không từ hook.

Các con số là cấu hình app, không phải giới hạn nhà cung cấp.

---

## 10. Đồng bộ tự động đa máy

### 10.1. Mô hình delivery

Dùng **at-least-once delivery + idempotent ingestion**.

Không tuyên bố “exactly once” cho toàn bộ chuỗi provider → hook → network. Có thể bảo đảm cùng event đã capture và retry không được cộng chi phí thêm.

### 10.2. Scheduled worker

Windows là môi trường P0:

- Cài một task theo user, chạy mỗi phút và khi đăng nhập.
- Chạy không bật cửa sổ console; không yêu cầu quyền Administrator nếu không cần.
- Dùng Python/entrypoint tuyệt đối; có working directory cố định, quoting đúng.
- Không cho hai worker chồng nhau; vẫn có lease trong database để tự bảo vệ.
- Scheduled task chạy dưới đúng user có quyền đọc keyring.
- `install`, `status`, `uninstall` phải idempotent; uninstall không xóa usage.

Linux systemd user timer và macOS launchd có thể bổ sung sau; không báo đã hỗ trợ nếu chưa test. Core storage/transport phải portable.

Task chỉ kiểm tra local queue. **Queue rỗng thì không gọi API, không ping Neon, không tải bảng giá.**

### 10.3. Default sync settings

```yaml
telemetry:
  enabled: true
  registered_projects_only: true

sync:
  enabled: true
  scheduler_interval_seconds: 60
  initial_batch_size: 25
  max_batch_size: 100
  max_request_bytes: 131072
  request_timeout_seconds: 20
  worker_time_budget_seconds: 45
  lease_seconds: 120
  retry_initial_seconds: 5
  retry_max_seconds: 3600
  use_full_jitter: true

retention:
  acknowledged_local_days: 30
  diagnostics_days: 14
```

Giảm batch theo byte size, không chỉ event count. Các giá trị có thể điều chỉnh sau benchmark.

### 10.4. Thuật toán sync

```text
if local queue has no due events AND emergency spool has no completed files:
    exit without network

acquire worker lease
import completed emergency-spool files

while within time budget:
    claim a bounded batch in a short SQLite transaction
    send stable event payloads over HTTPS

    if authenticated response contains per-event ACKs:
        mark accepted/duplicate as ACKed in local transaction
        quarantine permanent rejects
        reschedule transient failures
    else:
        preserve events and schedule retry

release lease
```

Không tạo `event_id` mới khi retry, đổi batch size hoặc thay API key.

### 10.5. Xử lý lỗi

| Trường hợp | Hành vi |
|---|---|
| Timeout, offline, 5xx | Backoff + jitter; giữ event |
| 429 | Tôn trọng `Retry-After`, trong giới hạn an toàn |
| 401/403 | Pause upload, hiện credential diagnostic; vẫn capture local |
| 413 | Chia batch nhỏ hơn; event đơn quá lớn thì quarantine |
| Schema không hỗ trợ | Quarantine có nguyên nhân; không lặp vô hạn |
| Server commit nhưng client mất ACK | Gửi lại; server trả duplicate |
| Worker crash trước khi ACK local | Lease hết hạn; gửi lại cùng ID |
| Server trả 200 nhưng ACK thiếu ID | Chỉ ACK các ID thực sự được xác nhận |
| Neon quota/storage limit | Đối xử như remote unavailable; không mất backlog |
| User thu hồi một device key | Device đó dừng upload; máy khác không bị ảnh hưởng |

Mọi error message lưu local phải qua allowlist/redaction.

### 10.6. Không cần đồng bộ SQLite hai chiều

Client không cần replica toàn bộ Neon database. Chỉ upload outbox và tải báo cáo khi được yêu cầu.

`agentops report --offline` không được cộng bừa local totals với cloud cache rồi gây trùng. Hiển thị hai phạm vi riêng hoặc dedup bằng event ID nếu đã implement rõ ràng.

---

## 11. Chống trùng và lựa chọn nguồn usage

### 11.1. Transport dedup

Primary key trung tâm là `event_id`.

Server giữ canonical envelope đã validate. Khi gặp ID có sẵn:

- Envelope giống nhau về ngữ nghĩa JSON: ACK `duplicate`.
- Envelope khác: `event_id_conflict`, không sửa dữ liệu gốc, không tính cost lần hai.

Không dùng client-supplied hash để tin rằng hai payload giống nhau. Hash phía server có thể tối ưu, nhưng phép kiểm tra conflict phải đáng tin cậy.

Không đưa `received_at` hoặc batch ID vào nội dung so sánh vì retry có thể khác những giá trị này.

### 11.2. Source-level dedup

Nếu provider có ID riêng từng attempt với phạm vi rõ: thêm unique index trên khóa đã normalize theo đúng namespace.

Nếu không có: để `native_attempt_id/source_record_id` là `null`. **Không hash chỉ model + token + timestamp gần nhau để loại trùng**, vì hai request hợp lệ có thể tiêu thụ giống nhau.

Installer phát hiện đăng ký receiver trùng và cảnh báo về nhiều config layers. Điều này giảm rủi ro nhưng không chứng minh provider không bao giờ gửi callback lặp.

### 11.3. Không double count giữa hook và log/import

Mỗi session có `usage_source` authoritative: hook hoặc một fallback đã chọn.

- Log reconciliation có thể so sánh số liệu nhưng không cộng thêm vào hook stream.
- Không tự switch nguồn giữa session khi chưa có ranh giới coverage rõ.
- Import lại cùng log record phải có `source_record_id` ổn định.
- Import báo cáo billing tổng hợp đi vào billing ledger, không giả làm model request.
- Thay nguồn có thể cần rebuild projections, nhưng không sửa/xóa event gốc.

MVP cho phép quy tắc đơn giản: một nguồn tính usage trên mỗi session. Partial coverage phải được hiển thị, không tự lấp bằng số đo không tương thích.

---

## 12. Cloud database: schema và transaction

### 12.1. Các bảng bắt buộc

| Bảng | Khóa và trường chính | Mục đích |
|---|---|---|
| `devices` | UUID, label, created_at, last_event_at | Registry máy; không hardware fingerprint |
| `projects` | UUID, slug, created_at, archived_at | Registry project ổn định |
| `sessions` | UUID nội bộ, device/provider/native_session, source, first/last seen | Session theo execution environment |
| `telemetry_events` | event_id, envelope, columns phục vụ query | Event bất biến |
| `price_versions` | ID, provider, model, basis, effective interval, rates, source | Bảng giá có lịch sử |
| `cost_evaluations` | event_id + revision, status, amount, price_id, assumptions | Derived estimates, có revision |
| `expenses` | ID, category, currency, amount, paid_at, source, external_id | Tiền thực trả hoặc khoản ghi nhận rõ nguồn |
| `budgets` | ID, metric, scope, currency, period, amount | Ngân sách mềm |
| `budget_notifications` | budget_id + period + threshold | Chống thông báo lặp |
| `config_snapshots` | config_revision, catalog SHA, selected IDs | Metadata cấu hình, không chứa code/prompt |
| `schema_migrations` | version + checksum + applied_at | Quản lý DB migrations |

Một owner cá nhân trong MVP; không cần bảng users, organizations hoặc RBAC nhiều tenant. Không suy ra rằng API công khai không cần authentication.

### 12.2. DDL định hướng cho event store

Codex phải hoàn thiện migration đầy đủ, constraints và indexes. Ví dụ lõi:

```sql
CREATE TABLE telemetry_events (
    event_id UUID PRIMARY KEY,
    schema_version INTEGER NOT NULL CHECK (schema_version = 1),
    device_id UUID NOT NULL REFERENCES devices(id),
    project_id UUID NOT NULL REFERENCES projects(id),
    session_id UUID NOT NULL REFERENCES sessions(id),
    event_kind TEXT NOT NULL,
    agent_provider TEXT NOT NULL,
    model_provider TEXT,
    model TEXT,
    billing_mode TEXT NOT NULL,
    status TEXT NOT NULL,
    source TEXT NOT NULL,
    source_record_id TEXT,
    occurred_at TIMESTAMPTZ NOT NULL,
    captured_at TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    input_tokens BIGINT CHECK (input_tokens >= 0),
    cached_input_tokens BIGINT CHECK (cached_input_tokens >= 0),
    output_tokens BIGINT CHECK (output_tokens >= 0),
    reasoning_output_tokens BIGINT CHECK (reasoning_output_tokens >= 0),
    usage_quality TEXT NOT NULL,
    config_revision TEXT,
    envelope JSONB NOT NULL,
    CHECK (
        cached_input_tokens IS NULL OR input_tokens IS NULL
        OR cached_input_tokens <= input_tokens
    ),
    CHECK (
        reasoning_output_tokens IS NULL OR output_tokens IS NULL
        OR reasoning_output_tokens <= output_tokens
    )
);

CREATE INDEX telemetry_project_time_idx
    ON telemetry_events(project_id, occurred_at);

CREATE INDEX telemetry_device_time_idx
    ON telemetry_events(device_id, occurred_at);

CREATE INDEX telemetry_model_time_idx
    ON telemetry_events(model_provider, model, occurred_at);

CREATE UNIQUE INDEX sessions_source_identity_idx
    ON sessions(device_id, agent_provider, native_session_id);
```

Các categorical fields cần CHECK constraints hoặc lookup validation trong migration thực. Không tạo global unique index cho `source_record_id` nếu chưa định nghĩa namespace tương ứng.

Lưu typed columns và envelope cùng transaction; không cho chúng sai lệch. Envelope chỉ có các trường canonical đã cho phép, không phải raw hook payload.

### 12.3. Transaction ingest

Sau authentication và validation:

1. Lấy `device_id` từ credentials.
2. Upsert device metadata theo ID tin cậy; không cho event đổi quyền hoặc credential.
3. Đăng ký project ID mới từ manifest nếu token có scope phù hợp; không tự đổi slug project đã tồn tại bằng mọi event.
4. Resolve/upsert session.
5. Insert event hoặc trả duplicate/conflict.
6. Tạo cost evaluation revision đầu tiên nếu là usage event.
7. Commit.
8. Mới trả ACK.

Ưu tiên một batch transaction cho các event hợp lệ đã phân loại. Có thể dùng SQL function/CTE để giảm round trips. Nếu có race khi cùng ID được insert đồng thời, unique constraint là hàng rào cuối; xử lý lại thành duplicate/conflict, không trả ACK sai.

Invalid events được trả trạng thái rejected riêng; nếu phần transaction hợp lệ thất bại thì không ACK nhóm đó.

Không dùng `ctx.waitUntil()` để ghi dữ liệu sau khi đã ACK: client có thể xóa local event trong khi server chưa commit.

### 12.4. Cost revisions

`cost_evaluations` có primary key `(event_id, revision)`.

Revision 1 do ingest tạo. Repricing là thao tác explicit, sinh revision tiếp theo cùng `calculation_run_id`, lý do và bảng giá được dùng.

View `current_cost_evaluations` chọn đúng một revision hiện hành trên mỗi event. Mọi báo cáo phải query view này, không SUM tất cả revisions.

Usage gốc bất biến; thay đổi bảng giá không âm thầm làm báo cáo lịch sử thay đổi.

### 12.5. Local PostgreSQL và Neon

Không giả định Neon HTTP driver kết nối thẳng đến PostgreSQL Docker thông thường.

Phải chọn và ghi trong ADR một cách test:

- Repository interface có implementation TCP cho local test và HTTP cho Neon; dùng cùng SQL/migrations, cùng conformance tests; hoặc
- Dùng Neon local proxy phù hợp nếu tooling được xác minh.

Mặc định chọn cách thứ nhất để dev không cần credentials cloud. Staging test với Neon HTTP vẫn là release gate trước production. [S04]

### 12.6. Query performance và storage

Không partition ngay trong MVP. Dùng indexes vừa đủ; pagination cho event listing; date-range limits cho reports.

Không lưu full prompt/response để “dành dùng sau”. Envelope normalized và indexes cũng chiếm storage, vì vậy phải đo kích thước thật, không ước đoán chỉ từ số token.

Ghi telemetry retention policy nhưng **không tự xóa cloud events trong MVP**. Cung cấp export và storage report trước; sau này chỉ prune bằng quy trình rõ ràng, có archive và không làm mất khả năng dedup.


---

## 13. HTTP API contract

### 13.1. Endpoints

Các route sau là thiết kế cần triển khai, không phải API của Neon:

| Method | Route | Quyền | Hành vi |
|---|---|---|---|
| GET | `/healthz` | Public | Trả phiên bản service, không query database |
| POST | `/v1/events/batch` | `events:write` | Ingest batch, trả ACK theo từng event |
| GET | `/v1/usage` | `reports:read` | Tổng hợp token và chất lượng dữ liệu |
| GET | `/v1/costs` | `reports:read` | Estimate theo metric được chọn |
| GET | `/v1/expenses` | `reports:read` | Tiền thực trả được ghi nhận riêng |
| POST | `/v1/expenses/import` | `admin:write` | Import ledger có idempotency |
| GET | `/v1/projects` | `reports:read` | Registry và phạm vi dữ liệu |
| GET | `/v1/devices` | `reports:read` | Registry và lần nhận dữ liệu gần nhất |
| GET | `/v1/events/export` | `reports:read` | Export phân trang, không chứa secrets |
| GET | `/v1/budgets/status` | `reports:read` | Ngân sách mềm và độ đầy đủ số liệu |
| POST | `/v1/budgets/import` | `admin:write` | Tạo/cập nhật budget có version |
| POST | `/v1/pricing/import` | `admin:write` | Import bảng giá đã kiểm tra |
| POST | `/v1/costs/reprice` | `admin:write` | Reprice phạm vi hữu hạn, explicit |

Không xây generic SQL endpoint. Tất cả query parameter dùng allowlist và SQL parameterized.

Report mặc định có phạm vi tháng hiện tại theo timezone người dùng, không query toàn bộ lịch sử. `from` bao gồm, `to` không bao gồm. API nhận RFC 3339 với timezone; CLI chuyển khoảng ngày địa phương sang UTC.

### 13.2. Batch request

```http
POST /v1/events/batch
Authorization: Bearer <device-token>
Content-Type: application/json
```

```json
{
  "schema_version": 1,
  "batch_id": "436ee2b0-46cc-4c92-a095-984f252b2e65",
  "events": []
}
```

`events` trong request thật phải có 1–100 canonical events; mảng rỗng ở trên chỉ mô tả cấu trúc. `batch_id` phục vụ trace, **không phải khóa chống trùng nghiệp vụ**.

Giới hạn ban đầu do app đặt: body 128 KiB, canonical event 16 KiB, tối đa 100 events. Receiver local giới hạn raw hook input riêng trước parse; không đọc stdin vô hạn.

Trước khi gọi database: kiểm tra authorization, content type, body limit, schema, device binding và giới hạn từng trường. Không để token sai làm đánh thức Neon.

### 13.3. Batch response và ACK

```json
{
  "schema_version": 1,
  "batch_id": "436ee2b0-46cc-4c92-a095-984f252b2e65",
  "received_at": "2026-11-08T06:45:00Z",
  "results": [
    {
      "event_id": "1a90db91-0fb0-4908-8b29-57238bfeb714",
      "status": "accepted"
    },
    {
      "event_id": "da407123-ecc2-4e53-979a-22d935d0e225",
      "status": "duplicate"
    },
    {
      "event_id": "03765f9e-0479-44ac-a585-678fc4039e03",
      "status": "rejected",
      "code": "event_id_conflict",
      "retryable": false
    }
  ]
}
```

Quy tắc:

- `accepted` và `duplicate` là ACK bền vững, chỉ được trả sau commit/kiểm tra dữ liệu đã commit.
- Không trả `accepted` chỉ vì đã đẩy công việc vào một promise.
- `rejected` là lỗi vĩnh viễn đã biết; client quarantine, không xóa.
- Lỗi hạ tầng khiến transaction không commit: trả 503, không ACK phần chưa chắc chắn.
- Batch có thể có cả accepted và rejected. HTTP 200 không có nghĩa mọi event thành công.
- Envelope tổng không hợp lệ: HTTP 400. Unauthorized: 401/403. Body quá lớn: 413.
- Event ID lặp trong cùng request phải được phân loại trước transaction. Hai payload khác nhau cùng ID bị conflict.
- Response phải có schema validation ở client; không ACK một ID không nằm trong batch đã gửi.

### 13.4. Reports và số lớn

`GET /v1/costs` hỗ trợ:

```text
metric=api_estimate | api_equivalent
group_by=project | device | model | day | config_revision
from=<timestamp>
to=<timestamp>
project_id=<optional UUID>
device_id=<optional UUID>
timezone=Asia/Ho_Chi_Minh
```

Một response phải có `metric`, `currency`, phạm vi, timezone, `as_of_received_at`, số usage events, số có đủ usage, số đã định giá, số chưa định giá và lý do.

Mọi monetary amount là decimal string. Các tổng token có thể vượt phạm vi integer an toàn của JavaScript: SQL trả BIGINT/NUMERIC dưới dạng string; không ép qua `Number`. Với wire event riêng lẻ vẫn giữ giới hạn tại mục 8.

`known_amount` là tổng phần đã định giá, không được gắn nhãn tổng đầy đủ khi còn event thiếu dữ liệu. Lifecycle events không vào mẫu số coverage cho model requests.

Không trả toàn bộ events để CLI tự SUM cho mọi báo cáo. Aggregation chạy trong PostgreSQL, có indexes, timeout và giới hạn date range.

---

## 14. Pricing, cost engine và expense ledger

### 14.1. Ba nhóm số liệu không được cộng lẫn

| Metric | Nguồn | Ý nghĩa |
|---|---|---|
| `api_estimate` | Usage `api_metered` + bảng giá tương thích | Chi phí API ước tính, chưa phải hóa đơn |
| `api_equivalent` | Usage subscription + bảng giá API tương đương được xác minh | Chỉ số tham chiếu để so sánh, không phải tiền phải trả |
| `actual_expense` | Hóa đơn, khoản thanh toán hoặc nhập tay rõ nguồn | Tiền thực trả đã ghi nhận |

`billing_mode=unknown` vẫn lưu token nhưng mặc định không đưa vào hai metric estimate. Báo cáo phải có nhóm chưa phân loại.

Một subscription trả cố định hằng tháng không được nhân token với API price rồi gọi là actual cost. Khoản người dùng trả cho bên mời workspace được ghi theo số tiền người dùng cung cấp, không suy ra bằng bảng giá public.

Chi phí Neon, Cloudflare hoặc công cụ AI khác là `actual_expense` category riêng. Không trộn chi phí vận hành `agent-ops` vào cost inference mà không có breakdown.

### 14.2. Price version schema

Tối thiểu:

```text
price_id: UUID
model_provider: string
model_id: string
service_tier: string | null
modality: text
currency: USD
unit: per_million_tokens
input_rate: decimal
cached_input_rate: decimal | null
output_rate: decimal
effective_from: timestamp
effective_to: timestamp | null
source_url: string
verified_at: timestamp
verification_status: verified | example
mapping_notes: string | null
```

Các quy tắc:

- Giá dùng `NUMERIC`, rates không âm; source và ngày xác minh bắt buộc.
- Interval `[effective_from, effective_to)`; không có hai price versions cùng khóa áp dụng chồng thời gian.
- Match chính xác model/provider/tier, không fuzzy match hoặc đoán theo tên gần giống.
- Alias model chỉ được ánh xạ qua bảng/config đã duyệt và có lịch sử; không tự lấy giá model hiện hành cho lịch sử.
- `example` chỉ được dùng trong tests/demo database.
- Không tự suy ra ngày bắt đầu hiệu lực trong quá khứ từ ngày vừa đọc trang giá.
- API-equivalent chỉ tính khi có mapping có căn cứ; model không có giá công khai tương thích thì `unpriced`.
- MVP hỗ trợ token text thông thường; batch discounts, long-context tiers, audio/image/tool fees phải có điều kiện áp dụng rõ hoặc đánh dấu chưa hỗ trợ.
- Không cộng phí tool calls, cache writes hoặc context tiers bằng công thức ba mức giá khi chưa model hóa chúng.

Không scrape giá trong hook hoặc mỗi lần sync. Import bảng giá là tác vụ quản trị riêng, có preview, validation và audit.

### 14.3. Công thức mặc định

Với nguồn đã xác minh input bao gồm cached input:

```text
uncached_input = input_tokens - cached_input_tokens

amount =
    uncached_input * input_rate / 1_000_000
  + cached_input_tokens * cached_input_rate / 1_000_000
  + output_tokens * output_rate / 1_000_000
```

Reasoning đã là phần con của output thì không cộng thêm.

Ví dụ **giá giả chỉ dùng để test**:

```text
input_tokens        = 12,000
cached_input_tokens =  8,000
output_tokens       =  2,500

input_rate          = 2.00 USD / 1M
cached_input_rate   = 0.20 USD / 1M
output_rate         = 8.00 USD / 1M

amount = 4,000 * 2 / 1M + 8,000 * 0.2 / 1M + 2,500 * 8 / 1M
       = 0.008 + 0.0016 + 0.020
       = 0.0296 USD
```

Kết quả được tính bằng SQL `NUMERIC`, không dùng JavaScript/Python binary float. Giữ precision đến khi render; không làm tròn từng request về cent rồi mới cộng.

Nếu input hoặc output không biết: `insufficient_usage`, amount `null`.

Nếu cached count không biết:
- Giá cached khác input hoặc chưa biết điều kiện cache: không giả định cached=0.
- Chỉ tính được không cần cached breakdown khi căn cứ bảng giá xác nhận mọi input trong trường hợp đó có cùng đơn giá.
- Bounds/upper estimates chỉ thêm sau MVP và phải là metric khác.

### 14.4. Cost evaluation

Mỗi evaluation lưu:

```text
event_id, revision, calculation_run_id
metric: api_estimate | api_equivalent
status: priced | unpriced | insufficient_usage | unsupported | not_applicable
amount: NUMERIC | null
currency: string | null
price_id: UUID | null
calculator_version: string
assumptions: JSON
evaluated_at: timestamp
```

`not_applicable` dùng cho lifecycle events hoặc metric không phù hợp. Không tạo amount=0 cho các trường hợp unpriced.

Ingest giữ usage dù chưa định giá được. Lỗi dữ liệu giá được thể hiện trong evaluation; lỗi database thực sự phải rollback. Không để một model mới chưa có giá làm mất tất cả usage.

Repricing tạo revision mới và chuyển current revision atomically. Operation có ID riêng để retry cùng yêu cầu không tạo revision lặp. Báo cáo historical-as-calculated giữ được các revision cũ; báo cáo mặc định dùng revision current.

### 14.5. Expenses và actual cost

Expense import tối thiểu:

```json
{
  "external_id": "manual-subscription-2026-11",
  "category": "subscription",
  "account_alias": "personal-codex",
  "currency": "VND",
  "amount": "0",
  "paid_at": "2026-11-08T06:00:00Z",
  "period_start": "2026-11-01",
  "period_end": "2026-12-01",
  "source": "manual",
  "note": "Replace amount with the actual payment; this example is not real data."
}
```

Ví dụ không được import mặc định. `external_id + source + account_alias` hoặc expense ID là khóa idempotency; payload khác cùng ID là conflict, không tự ghi đè.

Cho phép số âm cho refund/credit có category và liên kết rõ; không gọi refund là token usage âm.

Giữ currency gốc; không cộng USD và VND. MVP không tự quy đổi ngoại tệ. Phân bổ subscription theo project là estimate quản trị, không phải actual charge theo project và chưa bắt buộc MVP.

Usage import tự động là mục tiêu chính; nhập khoản thanh toán định kỳ là luồng riêng, không biến việc thu token hằng ngày thành thao tác tay.

### 14.6. Model policies và đánh giá thay đổi

`model-policies.yaml` chỉ quản lý preference/task profile ở MVP. Không tự động đổi model hoặc effort trên VS Code khi chưa có adapter được hỗ trợ.

Lưu `config_revision` cùng usage để so sánh trước/sau đổi rules/skills. Báo cáo phải ghi đây là tương quan, không khẳng định tiết kiệm do thay skill: loại task, model, độ khó và cache có thể khác.

`task_id`, outcome và trạng thái `success` cần dữ liệu rõ ràng. Không lấy số commit làm số task thành công; không tự tuyên bố có metric cost/successful-task khi thiếu outcome.

---

## 15. Soft budgets và chất lượng dữ liệu

Budget schema:

```yaml
schema_version: 1
budgets:
  - id: personal-api-equivalent
    metric: api_equivalent
    scope:
      type: global
    currency: USD
    period: calendar_month
    timezone: Asia/Ho_Chi_Minh
    amount: "50.00"
    notify_at_percent: [50, 80, 100]
```

Đây là ngân sách minh họa, không phải mức chi người dùng đã chọn.

- Mỗi budget chọn đúng một metric và currency.
- Hỗ trợ global hoặc project; device scope không cần cho MVP.
- Tháng tính theo timezone cấu hình, không theo tháng UTC một cách ngầm định.
- Đánh giá sau ingest có dữ liệu mới hoặc khi người dùng mở báo cáo; không chạy cloud cron chỉ để query database rỗng.
- Nếu known amount đã vượt ngưỡng thì cảnh báo vượt; nếu chưa vượt mà dữ liệu thiếu, trạng thái `incomplete`, không khẳng định còn trong ngân sách.
- Thông báo idempotent theo budget version + period + threshold; điều chỉnh budget có version.
- Cảnh báo lưu trong `budget_notifications`, hiển thị trong CLI/status. Toast desktop là optional; không để lỗi thông báo làm fail ingest.
- **Không chặn Codex, không dừng request và không thay đổi model.** Đây là soft budget, không phải cơ chế enforce billing cap.

Data-quality report tối thiểu: usage events nhận được, events thiếu token, model chưa có giá, unknown billing mode, source experimental, last cloud receipt theo device, local pending/quarantine và những môi trường chưa kiểm chứng.

“Usage đầy đủ trong số event đã nhận” không tương đương “bắt được 100% request”. Với máy offline, cloud chỉ biết lần liên lạc cuối, không biết chính xác backlog hiện tại.

---

## 16. Authentication, secrets và quyền riêng tư

### 16.1. Mô hình đơn giản cho cá nhân

Mỗi installation có token upload riêng; token report riêng có thể cấp cho máy cần đọc toàn bộ báo cáo.

MVP dùng opaque random tokens đủ entropy, ít nhất 32 random bytes cho phần secret. Dạng đề xuất:

```text
ao_<key-id>_<random-secret>
```

Worker giữ registry nhỏ trong secret binding, gồm `key_id`, hash SHA-256 của token đầy đủ, `device_id`, scopes và trạng thái revoked. Hash token entropy cao; không áp dụng thiết kế này cho password do người dùng tự đặt.

Ưu điểm thiết kế: xác thực request sai trước khi gọi database. Đây là lựa chọn MVP do `agent-ops` đặt ra, không phải tính năng authentication tự có của Neon.

Có script quản trị offline để sinh/rotate/revoke token, xuất secret registry để owner cập nhật Worker. Không cần endpoint đăng ký public, hệ thống account, OAuth hoặc UI admin.

Không lưu token plaintext vào Git hoặc log. Hiện token một lần khi tạo; client nhập qua prompt ẩn, không qua tham số command line có thể lưu shell history.

### 16.2. Phân quyền

| Credential | Quyền |
|---|---|
| Device writer | `events:write`, project registration được giới hạn theo policy; chỉ gửi event mang device ID đã bind |
| Report reader | `reports:read`; đọc toàn bộ dữ liệu của owner cá nhân |
| Admin token | Import pricing/expenses/budgets, reprice; không cài trong hook |
| DB migration role | DDL, chỉ dùng từ môi trường deploy tin cậy |
| DB application role | Chỉ các DML/function cần thiết; không owner/superuser |

Neon connection string chỉ ở secret của API/deploy. Client coding không cần hoặc nhận DB password. Cloudflare hỗ trợ secret bindings; dùng cơ chế đó thay vì đặt secrets trong `wrangler.jsonc`. [S06]

Token upload không được tự cấp thêm scope hoặc đổi device ID. Auth từ body là không hợp lệ.

### 16.3. Client security

- Dùng OS credential store theo đúng execution user.
- Nếu keyring không khả dụng, `doctor` báo rõ; fallback file phải opt-in, hạn chế quyền và có cảnh báo.
- Không ghi `Authorization`, database URL, raw provider errors hoặc payload gốc vào logs.
- HTTP chỉ được cho phép trong local development trên loopback; production bắt buộc HTTPS.
- Không tự follow cross-origin redirects kèm credential.
- Chỉ cấu hình endpoint trong local user config đã tin cậy, không lấy từ repo manifest.
- Path trong manifest phải relative và nằm trong project/catalog root đã cho phép. Chặn `..`, absolute path và symlink escape.
- Không chạy shell commands từ manifest project, skill metadata hoặc nội dung hook input.
- Hook installer merge đúng phần do nó sở hữu, backup và preview; không xóa hook người dùng đang có.

### 16.4. Allowlist telemetry

Được upload: IDs, timestamps, model, token counts, source/version, config hash và các alias do người dùng cho phép.

Không upload mặc định: prompt, model response, file contents, tool input/output, terminal output, Git remote URL, absolute path, username, credentials, thông tin thanh toán đầy đủ.

Các trường string như slug/model/alias vẫn có thể chứa dữ liệu riêng: giới hạn chiều dài, không tự lấy từ prompt và cho phép alias trung tính. Diagnostics phải qua cùng chính sách.

Không cần lưu raw hook JSON để vận hành MVP. Debug capture nếu thêm phải opt-in, local-only, có expiry và cảnh báo; tuyệt đối không bật mặc định.

---

## 17. CLI interface và trải nghiệm sử dụng

### 17.1. Thiết lập một lần

```bash
# Device local initialization; does not enable global hooks implicitly.
agentops setup --api-url https://your-agentops-api.example

# Run inside a project; writes project manifest with a persistent UUID.
agentops init --profile backend-python
agentops sync --dry-run
agentops sync

# Preview before changing machine-wide settings.
agentops hooks install --provider codex --dry-run
agentops hooks install --provider codex
agentops scheduler install --dry-run
agentops scheduler install

# Verify trust, compatibility, paths, local DB, scheduler and auth.
agentops doctor
```

CLI phải giải thích bước trust/review của Codex khi cần, không tự vượt approval. `setup` không tự upload dữ liệu cũ.

Dùng placeholder URL ở trên, không hardcode endpoint production. Setup máy thứ hai tạo device ID/token riêng nhưng clone project giữ nguyên project ID.

### 17.2. Hằng ngày

```bash
agentops status
agentops usage --period month --group-by project
agentops cost --metric api-equivalent --period month --group-by model
agentops cost --metric api-estimate --period month --group-by project
agentops expenses --period month
agentops budget status
agentops report --days 30 --format json
```

CLI dùng dấu gạch nối cho option values nếu cần, map rõ sang enum có dấu gạch dưới trong API. Không có command `collect` bắt buộc hằng ngày.

### 17.3. Khắc phục sự cố và quản trị

```bash
agentops sync --dry-run
agentops config status
agentops hooks status
agentops hooks uninstall
agentops scheduler status
agentops scheduler uninstall
agentops telemetry sync --once
agentops telemetry queue
agentops telemetry quarantine list
agentops report --offline
agentops export --format jsonl --output ./exports/events.jsonl
agentops pricing import ./verified-prices.yaml --dry-run
agentops expenses import ./expenses.json --dry-run
agentops budget import ./budgets.yaml --dry-run
```

`agentops sync` là đồng bộ cấu hình; `agentops telemetry sync` là upload events. Không dùng cùng một lệnh mơ hồ cho cả hai.

Các lệnh ghi state có dry-run ở nơi có ý nghĩa. Reprice, delete, reset, quarantine retry và credential rotation phải explicit, không âm thầm sửa dữ liệu.

Quy ước exit code: 0 thành công; nonzero cho lỗi thông thường; mã cụ thể được mô tả trong CLI docs. **Hook receiver ngoại lệ: fail-open**, không truyền lỗi telemetry thành quyết định ngăn agent chạy.

Output `--json` phải máy đọc được, không lẫn progress text hoặc ANSI colors. Human output phải luôn ghi metric, currency, phạm vi và cảnh báo coverage.

---

## 18. Local development và deployment

### 18.1. Local workflow

Repository phải cung cấp hướng dẫn chạy được, phù hợp implementation thực:

```bash
uv sync --locked
npm ci
docker compose -f deploy/compose.yaml up -d
npm run db:migrate:local
npm run api:dev
uv run pytest
npm run test
```

Codex phải tạo scripts tương ứng trước khi README tuyên bố các lệnh trên dùng được.

Tách `environment=development|test|production`; dev fixtures không được import vào production. CI dùng database test riêng; tests không đọc credentials user hoặc file Codex thật.

Do Worker production dùng Neon HTTP còn PostgreSQL local dùng TCP, cần adapter test theo mục 12.5. Không gọi file `.env` là secret store an toàn mặc định; `.env` local phải gitignored và chỉ có dữ liệu dev.

### 18.2. Deployment sequence

1. Owner tạo Neon project/database, chọn region phù hợp; không tự bật paid plan.
2. Tạo migration role và app role có quyền tối thiểu.
3. Chạy migrations đã kiểm thử; lưu checksum.
4. Cấu hình Worker secrets: database URL, token registry và môi trường.
5. Deploy API, kiểm tra `/healthz`, rồi smoke test có authentication.
6. Import bảng giá đã xác minh; model chưa có giá vẫn phải collect usage được.
7. Cài client trên máy đầu, đăng ký project, cài hooks và scheduler với approval.
8. Thực hiện một phiên Codex thật có kiểm soát để xác minh adapter.
9. Cài máy thứ hai, clone cùng project; xác nhận tổng hợp cùng project ID.
10. Export/backup và thử restore vào database test trước khi tuyên bố MVP dùng được.

Production deploy, tài nguyên cloud, credentials và phiên coding thật cần quyền thực tế. Khi không có, Codex hoàn thành code/tests local và ghi release gates còn mở, không tự bịa kết quả.

### 18.3. Không đánh thức Neon vô ích

Neon có scale-to-zero; database queries và cold starts phải được tính vào thiết kế vận hành. [S08]

- Scheduler mỗi phút chỉ nhìn local state; queue và spool rỗng thì không network.
- Không heartbeat database mỗi máy mỗi phút.
- `/healthz` không query DB; readiness có DB chỉ khi thao tác kiểm tra rõ ràng.
- Không cloud cron cập nhật budget khi không có usage.
- Reports chỉ tải khi được yêu cầu; CLI có thể cache ngắn nhưng phải hiển thị cache timestamp.
- Ingest batch vừa phải; tăng batching window được cấu hình để cân bằng độ mới và số request.
- Không đảm bảo “miễn phí mãi”: cần theo dõi storage, compute, requests và limits thực tế của mọi dịch vụ.

---

## 19. Backup, recovery và vận hành

### 19.1. Backup

Local SQLite dùng Backup API hoặc cơ chế snapshot được hỗ trợ; không copy riêng file `.db` đang có WAL rồi coi đó là backup nhất quán. [S10]

Cloud cần export độc lập ngoài Neon: events canonical, pricing versions, cost revisions, expenses, budgets, projects/devices và schema version. Export không chứa token registry hoặc DB password.

MVP cung cấp cả JSONL export cho dữ liệu portable và hướng dẫn `pg_dump`/restore cho database cá nhân đơn giản; không coi dump là giải pháp HA/PITR đầy đủ. `pg_dump` chỉ dump một database, không tự bao gồm mọi cluster-level object. [S11]

Tần suất backup do owner cấu hình; mặc định đề xuất hằng ngày khi có dữ liệu mới, nhưng không tạo automation cloud khi chưa được cho phép. Archive phải có checksum và restore test.

### 19.2. Recovery scenarios

| Sự cố | Kỳ vọng |
|---|---|
| Tắt Codex ngay sau local commit | Worker sau đó vẫn upload event |
| Mất mạng hoặc remote unavailable | Backlog local giữ nguyên |
| SQLite bị lock | Capture ghi emergency spool |
| SQLite hỏng | Dừng thao tác nguy hiểm, giữ file gốc, hướng dẫn restore; không tự xóa DB |
| Mất máy trước khi upload | Có nguy cơ mất events chỉ tồn tại trên máy đó; phải nói rõ |
| Server mất ACK | Retry cùng ID không tăng usage/cost |
| Restore cloud từ backup cũ | Đối chiếu khoảng thiếu, replay archive/local retained ACKed events có ID cũ nếu còn |
| Thu hồi token một máy | Máy đó vẫn capture local, không còn upload |
| Bảng giá sai | Reprice có revision/audit, không sửa usage gốc |
| Neon đầy storage | Giữ local backlog; cảnh báo, không tự nâng plan hoặc xóa cloud data |

Không hứa RPO=0. ACK có nghĩa server đã commit tại thời điểm đó, không có nghĩa event chắc chắn còn trong backup mới nhất sau một thảm họa.

### 19.3. Observability của chính collector

Structured logs chỉ chứa error code, event/batch IDs cần thiết và durations; không log body/secret.

Các health fields: local queued count, oldest pending age, last successful sync, quarantined count, spool count, collector version, compatibility status, scheduler status và hook installed/trusted/observed status riêng.

Không coi “đã cài hook” là “đã quan sát usage”. Không coi không có event gần đây là chắc chắn collector lỗi; có thể người dùng không dùng agent.

---

## 20. Testing và CI bắt buộc

### 20.1. Test matrix

| Nhóm | Các trường hợp bắt buộc |
|---|---|
| Schema | Missing/null usage, negative tokens, unsafe integer, malformed timestamp, unknown properties |
| Normalization | Delta/cumulative, reset epoch, cached subset, reasoning subset, missing model, retries |
| Privacy | Prompt/response/path/token không xuất hiện trong SQLite envelope, cloud request hoặc logs |
| Outbox | Concurrent capture, lock timeout, spool-only backlog, crash/lease recovery, disk-full simulation |
| Transport | Offline, 429, 413 split, 5xx, invalid ACK, missing ACK ID, auth revoked |
| Idempotency | Same event retry, same ID different body, concurrent same ID, duplicate IDs trong batch |
| Pricing | Exact decimal, missing price, cached unknown, effective intervals, unsupported tier |
| Repricing | Retry operation không tạo revision lặp; report không SUM nhiều revisions |
| Subscription | API-equivalent và expense ledger không cộng vào nhau |
| Identity | Hai máy cùng project; cùng folder name khác UUID; Windows/WSL tách device |
| Config sync | Dry-run, pinned SHA, preserved manual section, drift conflict, path traversal |
| Hook installer | Idempotent merge, uninstall đúng phần sở hữu, paths có space/Unicode |
| Scheduler | Install/status/uninstall; worker không chạy chồng; không network khi rỗng |
| API auth | Invalid key, revoked key, forged device ID, report scope, admin scope |
| Recovery | Restore/export/replay không double count |
| Reports | Half-open date range, local month boundary, unknown coverage, currency separation |

Không chỉ mock mọi database access. Integration tests phải chạy SQL/migrations thật trên PostgreSQL local, và conformance tests cho HTTP Neon ở staging khi có quyền.

CI cơ bản chạy Python lint/type/tests, TypeScript strict/tests/build, JSON Schema fixtures, migration checks và security/redaction tests. Có ít nhất Windows client job và Linux API/database job. Không tự tuyên bố support macOS nếu chưa test scheduler trên đó.

### 20.2. Golden fixtures

Fixtures synthetic phải gắn `synthetic=true` trong metadata test ngoài production envelope. Fixtures từ phiên thật phải sanitized và ghi agent/frontend/adapter version, thời điểm kiểm chứng, nguồn và ngữ nghĩa field.

Cùng bộ event/price fixtures phải chạy qua ingestion SQL thật và kiểm tra kết quả expected decimal. Không test công thức float bản client rồi cho rằng SQL đúng.

Ví dụ golden đã biết:

```text
Token fixture trong mục 14.3 -> "0.029600000000" USD
Replay cùng event 10 lần      -> 1 usage event, amount không đổi
Cùng ID nhưng output khác    -> conflict, amount không đổi
Thiếu model price            -> event được lưu, amount null
Thiếu usage                  -> event được lưu, insufficient_usage
Reasoning subset có/không    -> amount như nhau nếu total output như nhau
```

### 20.3. Performance targets

Đây là mục tiêu phải đo, không phải kết quả đã đạt:

- Hook không network; capture P95 mục tiêu dưới 300 ms trên máy tham chiếu, phải báo cold-start và warm-start riêng.
- Hook timeout cấu hình có biên an toàn; quá tải fallback spool, không block coding.
- Worker có time budget, không chạy vô hạn khi offline.
- Benchmark ít nhất 100.000 synthetic model-request events trong database test.
- Report theo project/model trong phạm vi 30 ngày phải có query plan và thời gian đo; không hứa độ trễ cloud cold start cố định.
- Đo số bytes/event gồm indexes để ước lượng retention/storage thay vì đoán.

Khi target chưa đạt, ghi số thực đo và nguyên nhân; không tự nới target rồi đánh dấu pass.

---

## 21. Definition of Done — nghiệm thu MVP

MVP hoàn thành khi tất cả điều kiện bắt buộc dưới đây có bằng chứng:

- [ ] Cài được Python client và chạy các lệnh documented trong môi trường sạch.
- [ ] Config sync tạo AGENTS.md/skills đúng scope, ghim revision, không ghi đè hướng dẫn thủ công.
- [ ] Project ID giữ nguyên qua clone; device ID riêng mỗi installation.
- [ ] Codex hook compatibility được kiểm chứng trên frontend/version được công bố hỗ trợ.
- [ ] VS Code có smoke test thật, hoặc trạng thái chưa kiểm chứng được ghi rõ và chưa claim hoàn thành gate.
- [ ] Một model request được capture không cần người dùng gõ collect.
- [ ] Local SQLite/spool lưu event sanitized, không gọi cloud trong hook.
- [ ] Windows scheduler tự upload backlog, không bật console và không gọi API khi rỗng.
- [ ] Hai device gửi events về cùng Neon database và xem chung một report.
- [ ] Retry cùng event không tăng token hoặc cost; conflict không sửa dữ liệu cũ.
- [ ] Mất mạng rồi nối lại không mất event đã ghi bền vững.
- [ ] Cost engine có versioned pricing, decimal math, null semantics và repricing audit.
- [ ] API-estimate, API-equivalent và actual expenses hiển thị tách biệt.
- [ ] Model chưa có giá vẫn lưu usage và báo unpriced.
- [ ] Soft budgets báo incomplete khi thiếu dữ liệu, không giả vờ enforce quota.
- [ ] Device token không đọc report/admin ngoài quyền; revoke một máy không ảnh hưởng máy khác.
- [ ] Credentials và raw nội dung coding không vào Git, event envelopes hoặc logs.
- [ ] Export/backup và restore test có kết quả.
- [ ] Tests unit/integration/contract chạy; báo cáo test thật được lưu.
- [ ] README, compatibility matrix, operations, security và decisions đầy đủ.
- [ ] Các bước cần tài khoản/quyền mà chưa thực hiện được được ghi rõ, không gắn trạng thái deployed.

Không đánh dấu toàn bộ MVP hoàn thành chỉ vì code build được hoặc có dữ liệu demo.

---

## 22. Milestones thực hiện cho Codex

### M0 — Foundation và xác minh tích hợp

Tạo repository structure, tooling, schemas, decisions, compatibility report và fixtures. Kiểm tra phiên bản thực của Codex CLI/extension; ghi rõ supported/unsupported/unverified.

**Deliverable:** schema validation chạy được, test fixtures hợp lệ, không giả định token fields.

### M1 — Vertical slice cost đầu tiên

Implement canonical event capture → SQLite/spool → sync transport → local API → PostgreSQL → cost calculation → CLI report.

Dùng synthetic fixtures và test pricing trong môi trường test để chứng minh luồng hoàn chỉnh, nhưng không coi đó là usage thật.

**Deliverable:** event đầu tiên đi qua toàn bộ pipeline; replay không double count; missing price vẫn được lưu. Cost engine có ngay milestone này.

### M2 — Native hooks và thu thập tự động

Implement hook installer, receiver mapper, project association, fail-open behavior, scheduler Windows, diagnostics và credential setup.

**Deliverable:** phiên Codex thật trên phiên bản được hỗ trợ tạo usage tự động; mất mạng/restart phục hồi.

### M3 — Neon/Worker và đa máy

Deploy scripts, secret registry, device auth, Neon HTTP adapter, migrations, batch ACK, retry và cloud reports.

**Deliverable:** hai device IDs cùng gửi về một project; kiểm tra server-commit/client-lost-ACK; chưa có credentials thì staging gate vẫn mở.

### M4 — Catalog và quản lý cấu hình

Profiles, rules, skills distribution, manifest/lockfile, managed sections, dry-run, drift detection, config snapshots.

**Deliverable:** hai project chọn bộ cấu hình khác nhau; update/rollback theo pinned revision; không trộn context riêng.

### M5 — Báo cáo, budgets và hardening

Expense ledger, pricing imports/repricing, coverage, soft budgets, export/restore, tests/CI, security review, performance report và vận hành.

**Deliverable:** toàn bộ Definition of Done được kiểm tra; phần chưa kiểm chứng ghi rõ.

Thực hiện theo thứ tự nhưng không trì hoãn schema/config identity đến cuối: ngay M0/M1 phải có project/device IDs và config revision nullable để không phải bỏ dữ liệu đo sớm.

---

## 23. Nguồn chính thức và quy tắc cập nhật

Đã kiểm tra trong ngày **2026-11-08**. Các nguồn sau xác nhận khả năng/tính chất của sản phẩm, không có nghĩa phiên bản trên máy người dùng đã được kiểm chứng.

- **[S01] OpenAI — Codex hooks:** `https://learn.chatgpt.com/docs/hooks`  
  Lifecycle, model-request hooks, `token_usage` có thể null và trust/review. URL cũ `https://developers.openai.com/codex/hooks` hiện chuyển hướng về tài liệu Learn.
- **[S02] OpenAI — AGENTS.md:** `https://learn.chatgpt.com/docs/agent-configuration/agents-md`  
  Hướng dẫn theo phạm vi thư mục; cần đọc đúng precedence native.
- **[S03] OpenAI — Skills:** `https://learn.chatgpt.com/docs/build-skills`  
  Cơ chế skill và thư mục được hỗ trợ.
- **[S04] Neon — Serverless driver:** `https://neon.com/docs/serverless/serverless-driver`  
  HTTP/WebSocket, non-interactive transactions và yêu cầu proxy khi dùng driver với PostgreSQL local.
- **[S05] Neon — Pricing:** `https://neon.com/pricing`  
  Free projects, storage và compute; kiểm tra lại trước deploy, không xem là vô hạn.
- **[S06] Cloudflare — Worker secrets:** `https://developers.cloudflare.com/workers/configuration/secrets/`  
  Secret bindings và quản lý cấu hình nhạy cảm.
- **[S07] SQLite — WAL:** `https://www.sqlite.org/wal.html`  
  Same-host limitation, concurrency và thông tin WAL-reset bug/bản vá.
- **[S08] Neon — Scale to zero:** `https://neon.com/docs/introduction/scale-to-zero`  
  Compute idle và resume; không dùng polling database vô ích.
- **[S09] OpenAI — Reasoning usage:** `https://developers.openai.com/api/docs/guides/reasoning`  
  Ngữ nghĩa reasoning/output token cần đối chiếu với nguồn cụ thể.
- **[S10] SQLite — Backup API:** `https://www.sqlite.org/backup.html`  
  Cơ chế backup database đang hoạt động.
- **[S11] PostgreSQL — pg_dump:** `https://www.postgresql.org/docs/current/app-pgdump.html`  
  Logical export/restore và giới hạn phạm vi của dump.

Không dùng nội dung diễn đàn hoặc model memory làm nguồn duy nhất cho native payload, pricing hay provider limits. Khi tài liệu đổi, ghi compatibility decision và thêm fixture/test; không sửa bản mapping production không kiểm chứng.

---

## 24. Prompt bàn giao ngắn để bắt đầu triển khai

Có thể đặt file này tại `docs/agent-ops-implementation-spec.md` rồi gửi Codex:

```text
Hãy đọc docs/agent-ops-implementation-spec.md và triển khai repository agent-ops
theo đặc tả, không chỉ dựng skeleton hoặc viết kế hoạch.

Bắt đầu bằng kiểm tra repository hiện tại, đọc AGENTS.md, tạo
IMPLEMENTATION_PLAN.md và triển khai M0 rồi M1 thành một vertical slice chạy được.

Giữ cost management trong MVP; thu thập tự động qua hooks; SQLite chỉ làm
local outbox; dữ liệu tập trung ở Neon PostgreSQL qua API. Không thay thành
Supabase hoặc bắt tôi gõ lệnh collect mỗi ngày.

Kiểm chứng native hooks/payload trên phiên bản thực. Không coi token thiếu là
0, không tính trùng retry, không gọi API-equivalent là tiền subscription thực trả.

Viết tests cùng implementation. Không tự deploy production, đổi billing,
cài global hook/scheduled task hoặc thao tác tài nguyên trả phí khi chưa có
cho phép. Khi thiếu credentials, tiếp tục hoàn thiện local implementation
và tests; ghi rõ cloud/VS Code release gates chưa xác minh.

Kết thúc mỗi milestone bằng báo cáo file đã đổi, tests thực sự đã chạy,
kết quả và phần còn lại. Không đánh dấu hoàn thành khi chỉ có dữ liệu demo.
```

**Kết luận kiến trúc:** Git quản lý cách agent làm việc; project giữ context riêng; hook ghi telemetry tối thiểu; SQLite bảo vệ dữ liệu local khi offline; Worker xác thực/ingest; Neon tập trung usage và cost cho tất cả thiết bị. Cost được đo từ sớm nhưng luôn đi kèm nguồn, ngữ nghĩa, phiên bản giá và mức độ đầy đủ.
