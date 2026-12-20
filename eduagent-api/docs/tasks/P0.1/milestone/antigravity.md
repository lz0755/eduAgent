# P0.1 后端独立静态审查报告（Antigravity / bezeroaudit）

> **效力声明**：本报告仅为基于源码、迁移、契约与测试文件的**纯静态审查待复核证据**。本次审查**未执行任何终端命令、未启动数据库或服务、未访问外部服务、未读取环境变量/机密/私有日志**，**严禁也不得**用于签发 `G0`、受保护 CI、实测通过结论或 `J0-01` 联合验收。所有运行态断言均**不推定通过**。

## 1. 审查元数据与范围

| 项目 | 值 |
| --- | --- |
| 角色 / 会话 | `bezeroaudit` / `7bc1927435e1` |
| 唯一参照候选 SHA | `58c0f5ff240f4a7386a1d186843593e6f833f9c9`（由协作契约指定；因禁止执行命令，未通过 Git 校验工作树 `HEAD`） |
| 治理基线 SHA（文档记载） | `a89b1de586944c780e405aa5b5361bb4d9f667a3`（见 `eduagent-api/docs/tasks/P0.1/milestone/design.md`） |
| 契约声明版本与摘要（文档记载） | `0.1.0-rc.1` / `38a72d4b4f62b2ae7959fee4349f110620906aab498f25ee4e2b37d9cb88092a`（静态审查未计算文件哈希，待复核） |
| 本次唯一产出文件 | `eduagent-api/docs/tasks/P0.1/milestone/antigravity.md` |
| 静态审查总体结论 | **流程/证据阻断（待实测与补齐文档后复核）；代码层未发现可直接绕过权限或泄漏凭据的高危缺陷，但存在若干可改进缺陷与测试/证据缺口** |

### 1.1 已审读文件清单（共 36 个）

对照 `eduagent-api/docs/tasks/P0.1/milestone/design.md`（共列 37 条路径）核对：

- **设计清单内已读取（34 个）**：
  - 根配置与说明：`eduagent-api/README.md`、`.env.example`、`.gitignore`、`pyproject.toml`、`uv.lock`、`compose.yaml`、`alembic.ini`
  - 迁移：`eduagent-api/migrations/env.py`、`migrations/p0/p0_1_foundation.py`
  - 应用与路由：`eduagent-api/apps/api/main.py`、`routes.py`、`seed.py`、`apps/api/foundation/router.py`、`schemas.py`
  - 共享基础设施：`eduagent-api/shared/foundation/config.py`、`database.py`、`http.py`
  - 领域与样例：`eduagent-api/modules/foundation/service.py`、`fixtures.py`
  - 契约与样例：`eduagent-api/contracts/openapi.json`、`contracts/examples/p0/{login,me,logout,topics}.json`
  - 本地工具与评测：`eduagent-api/infra/local/export.py`、`verify_scope.py`、`evals/gate.py`、`evals/p0/evidence.py`
  - 测试：`eduagent-api/tests/p0/{conftest,test_sessions,test_database,test_contract,test_gate}.py`
  - 任务文档：`eduagent-api/docs/tasks/P0.1/milestone/design.md`
- **清单外允许读取（2 个）**：
  - `eduagent-api/tools/check_scope.py`（被 `infra/local/verify_scope.py` 调用）
  - 根目录 `EduAgent_接口契约与联调手册.md`
- **清单内缺失或未读取**：
  - `eduagent-api/docs/tasks/P0.1/milestone/review.md`：**经读取确认不存在**（见 `BLK-02`）
  - `eduagent-api/docs/tasks/P0.1/milestone/recheck.md`：未读取/不假定存在
  - `eduagent-api/docs/tasks/P0.1/milestone/antigravity.md`：本次新建

### 1.2 审查方法限制

- 因严禁运行终端命令且无目录列举工具，无法枚举 `eduagent-api/` 或 monorepo 根目录中是否存在清单外的未跟踪文件、额外模块、多余迁移或前端改动；须由 Codex 执行 `git status` 与全仓 `git diff` 确认。
- 未读取 `eduagent-web`、`verification`、`examples`、根 `README.md` 及任何 `.env`/日志/外部目录。

---

## 2. 分组静态验收评估（B0-01 ～ B0-04）

> 状态口径说明：`静态逻辑符合预期（未实测）` 仅表示按源码与 SQL 静态推演未见违背，**不代表测试已运行或已通过**。

### 2.1 B0-01：空库与重复迁移、样例导入保护、重启、OpenAPI 3.1 一致性及禁止未来能力

- **证据位置**：
  - `eduagent-api/compose.yaml`（L1-L18）
  - `eduagent-api/migrations/env.py`（L1-L21）
  - `eduagent-api/migrations/p0/p0_1_foundation.py`（L1-L133）
  - `eduagent-api/shared/foundation/config.py`（L1-L33）、`database.py`（L1-L36）
  - `eduagent-api/modules/foundation/fixtures.py`（L1-L69）、`apps/api/seed.py`（L1-L25）
  - `eduagent-api/apps/api/main.py`（L1-L49）、`routes.py`（L1-L10）、`foundation/router.py`（L1-L48）、`foundation/schemas.py`（L1-L69）
  - `eduagent-api/infra/local/export.py`（L1-L35）
  - `eduagent-api/contracts/openapi.json`、`contracts/examples/p0/{login,me,logout,topics}.json`
  - `eduagent-api/pyproject.toml`（L1-L25）、`uv.lock`
  - `eduagent-api/tests/p0/{conftest,test_database,test_contract}.py`
- **静态结论**：**静态逻辑基本符合预期，存在资源释放、契约细节与重启覆盖缺口（未实测，见 `IMP-01`、`IMP-05`、`IMP-07`、`IMP-08`、`CFM-02`、`CFM-03`）**。
- **核查要点**：
  1. **空库/重复迁移**：`migrations/env.py` L13-L17 拒绝无 `alembic_version` 的非空 `public` schema；`p0_1_foundation.py` 建表仅含 P0.1 基础 9 表（`tenant`、`account`、`session`、`course`、`classroom`、`membership`、`topic`、`topic_dependency`、`audit_event`）及 `btree_gist` 扩展；`membership` 使用复合外键与 `tstzrange(valid_from, valid_until, '[)')` GiST 排他约束防区间重叠；`topic_dependency` 通过复合外键 `(tenant_id, course_id, class_id, ...)` 阻止跨租户/跨课/跨班依赖，并通过 `AFTER INSERT OR UPDATE` 触发器 `enforce_dag()`（先对 `course` 行 `UPDATE` 串行化并发写入，再做递归祖先判环，抛 SQLSTATE `23514`）防环；`audit_event` 由 `preserve_audit` 触发器阻止 `UPDATE`/`DELETE`/`TRUNCATE`；`downgrade()` 显式抛 `RuntimeError` 禁止降级。**缺陷**：`migrations/env.py` L8-L21 未用 `try...finally` 调用 `engine.dispose()`（见 `IMP-01`）。
  2. **样例导入保护**：`shared/foundation/config.py` L27-L33 限定 `demo=True`、`postgresql+psycopg`、`127.0.0.1`、端口非空、用户名 `eduagent`、无 query、库名匹配 `eduagent_(demo|test_[0-9a-f]{16})`。`fixtures.py` L56-L64 校验 `public` 表集合完全相等，锁 `tenant` 表（`SHARE ROW EXCLUSIVE`），样例非空但任一表与预设集合不一致则拒绝重导，样例空但 `session`/`audit_event` 有历史也拒绝导入。**注意**：`fixtures.py` L67 使用无列名位置式 `INSERT`，当前 7 张表列顺序与 `p0_1_foundation.py` 逐一吻合，但对未来加列不够稳健（`IMP-09`）。
  3. **重启与健康探针**：`compose.yaml` 仅暴露 `db`（`127.0.0.1:55432:5432`）并挂载命名卷 `demo`，强制设置 `POSTGRES_PASSWORD`；不含 `api` 服务。`main.py` 提供 `/health/live`（不连库）与 `/health/ready`（校验库名与迁移头，`include_in_schema=False`）。`tests/p0/test_database.py` L114-L144 通过重启本机 `uvicorn` 子进程验证会话持久性与审计 4 条追踪号对账。**未覆盖**：PostgreSQL 容器重启后恢复（`CFM-02`）及 DB 完全失联时 `/health/ready` 返回 503。
  4. **OpenAPI 3.1 与服务/样例一致性**：`contracts/openapi.json` 为 `"openapi":"3.1.0"`、`"version":"0.1.0-rc.1"`，仅含 `POST /sessions`、`DELETE /sessions`、`GET /me`、`GET /courses/{id}/topics` 四个操作，无 `/api` 或 `/v1` 前缀，禁用 `/docs`、`/redoc`、`/openapi.json` 与尾部斜杠重定向（`main.py` L26-L27）；所有 schema 均含 `additionalProperties: false`；`contracts/examples/p0/` 共 4 文件 8 个样例（每操作 1 成功 + 1 拒绝），静态比对字段与 `fixtures.py`（`learner-a`、`db`、`a1`、`甲班`、`事务 A1`/`隔离 A1`）一致。存在 OpenAPI 精确度小瑕疵（`IMP-05`）。
  5. **禁止未来能力**：`pyproject.toml` 与 `uv.lock` 仅含 `alembic`、`fastapi`、`psycopg[binary]`、`sqlalchemy`、`uvicorn` 及 dev 组 `httpx`、`jsonschema`、`pytest`（全部来自 `https://pypi.org/simple`），无向量、模型、队列、PDF、worker、前端依赖或未来阶段路由/表/迁移。
- **未测项**：`docker compose` 空库构建、重复迁移与重导实测、PostgreSQL 容器重启、`export.py` 字节级比对与 SHA-256 核对、DB 宕机/超时下 503 行为、`REPEATABLE READ` 并发插环、非 superuser 安装 `btree_gist`。

### 2.2 B0-02：同名同号租户与班级隔离、伪造身份、Origin 校验

- **证据位置**：
  - `eduagent-api/modules/foundation/fixtures.py`（L9-L51）
  - `eduagent-api/modules/foundation/service.py`（L43-L58, L88-L128）
  - `eduagent-api/apps/api/foundation/router.py`（L13-L37）、`schemas.py`（L6-L15）
  - `eduagent-api/shared/foundation/config.py`（L17-L25）、`http.py`（L43-L63, L88-L94）
  - `eduagent-api/apps/api/routes.py`（L6-L10）
  - `eduagent-api/tests/p0/test_sessions.py`（L9-L83）
- **静态结论**：**静态逻辑符合预期（未实测）；存在 422 审计归属/校验优先级与重复 Cookie 处理细节待改进（见 `IMP-02`、`IMP-03`、`IMP-04`）**。
- **核查要点**：
  1. **同名同号隔离**：`fixtures.py` 构造租户 `A`/`B` 同名课程 `db`（`数据库`）与同号同班名 `a1`（`甲班`），并以标题后缀 `A1`/`A2`/`B1`/`B2` 区分；`service.py` L88-L128 所有查询的 `tenant_id`、`account_id` 均取自数据库 `session` 记录（从不取自请求体或查询参数），同时复核 `membership`、`classroom`、`course` 的租户、课程、班级及 `tstzrange` 有效窗口，未命中一律返回统一 `404 NOT_FOUND`。
  2. **伪造身份与参数注入**：`schemas.py` 所有输入/输出模型继承 `Strict`（`extra="forbid"`），`POST /sessions` 传入 `role`/`account_id`/`tenant_id`/`class_id` 会触发 `422`；`check_params()` 拒绝多余查询参数（如 `tenant_id=B`、`role=teacher`）及重复 `class_id`；`invalid_fields()`（`http.py` L43-L50）仅回传白名单字段名与错误类型，防止回显攻击者字段名或值。
  3. **Origin 校验与仅演示注册**：`routes.py` L9-L10 仅在 `settings.demo` 为 `True` 时注册 `POST /sessions`；`service.py` L44 校验 `settings.demo` 且 `request.headers.getlist("origin") == [settings.origin]`，拒绝缺失、`null`、后缀欺骗、逗号拼接及多头重复 `Origin`（返回 `403 ORIGIN_DENIED`），且失败时不吊销已有会话、不写入 `session`。
  4. **路径隔离缺陷关注**：`request.cookies.get(COOKIE)` 在多 `ea_session` Cookie 场景下不会拒绝歧义（见 `IMP-02`）；内部审计未细分 `404` 原因（见 `IMP-03`）；未登录时携带多余查询参数返回 `422` 而非 `401`（见 `IMP-04`）。
- **未测项**：`test_class_and_tenant_replay`、`test_origin_and_impersonation`、`test_matrix` 实跑结果；URL 编码特殊字符（如 `%2F`、空格、超长 `id`）与重复 `ea_session` Cookie 请求实测。

### 2.3 B0-03：学员/教师切换、撤权重放、会话到期/注销、CSRF、追踪审计可查、无凭据泄漏

- **证据位置**：
  - `eduagent-api/modules/foundation/service.py`（L19-L128）
  - `eduagent-api/apps/api/foundation/router.py`（L13-L48）
  - `eduagent-api/shared/foundation/http.py`（L16-L40, L65-L94）、`database.py`（L23-L26）
  - `eduagent-api/apps/api/main.py`（L16-L20）
  - `eduagent-api/tests/p0/test_sessions.py`（L86-L168）、`conftest.py`（L79-L97）
- **静态结论**：**核心安全边界静态逻辑符合预期（未实测）；存在切换吊销审计缺失、重复 Cookie、422 审计归属空值与若干测试覆盖缺口（见 `IMP-02`、`IMP-03`、`IMP-04`、`IMP-06`、`CFM-04`）**。
- **核查要点**：
  1. **会话存储与 Cookie 属性**：会话令牌用 `secrets.token_urlsafe(32)`（256 位熵，43 字符），数据库仅保存 SHA-256 字节摘要 `digest`；`csrf_token` 由 `sha256(b"csrf\0" + token)` 派生，不落库；`POST /sessions` 设置 `HttpOnly`、`SameSite=lax`、`Max-Age=3600`（`https:` 原点时加 `Secure`）；`DELETE /sessions` 清除 Cookie（`delete_cookie` 附相同属性）。
  2. **切换/撤权/到期/注销**：`authenticate()` 逐请求查库校验格式（`[\w-]{43}` ASCII）、存在性、`revoked_at` 与 `expires_at <= clock_timestamp()`，`DELETE /sessions` 用 `FOR UPDATE` 行锁串行注销，`me()`/`topics()` 逐请求从 DB 读取最新 `membership`、`role`、`permission_revision` 与有效期（不缓存在会话中）。`POST /sessions` 切换登录在校验通过后调用 `_revoke()` 吊销旧 Cookie 会话。
  3. **CSRF 绑定**：`logout()` 校验 `request.headers.getlist("x-csrf-token")` 唯一且用 `secrets.compare_digest`（UTF-8 `bytes` 对比，避免非 ASCII `TypeError`）匹配当前会话派生令牌，缺失、错误、他人令牌或多头重复均返回 `403 CSRF_DENIED` 且不吊销会话。
  4. **追踪与审计**：所有 HTTP 响应（含中间件捕获的 `500`/`503`）均设置 `X-Trace-Id` 与 `Cache-Control: no-store`，错误体含同值 `trace_id`；`transaction()` 用外层事务 + 内层 SAVEPOINT（`db.begin_nested()`）保证业务写失败回滚但 `audit_event` 仍落盘，成功写入与审计同事务提交（审计失败则整体回滚返回 `503`）。
  5. **凭据防泄漏**：`database.py` L25 开启 `hide_parameters=True`；`main.py` L17 仅记录 `demo`、`contract`、`migration`；`README.md` 启动命令带 `--no-access-log`；`http.py` 错误处理不回显原始异常/请求体/请求头；`evals/p0/evidence.py` 与 `tests/p0/conftest.py` 观测数据不含 Cookie/CSRF。
  6. **发现问题**：`topics()` `object_ref` 采用 `"course/" + sha256(course_id + "\0" + class_id)[:24]`（防日志注入，但需文档说明人工对账计算方式，见 `IMP-09`）；`login()` 切换吊销旧会话未单独记旧账号吊销事件（`IMP-06`）；`404`/`405` 未匹配路由不写 `audit_event`（`CFM-04`）；`test_sessions.py` 未测试同账号在线 `role` 变更（`learner <-> teacher`）、过期会话带有效 CSRF 调 `DELETE /sessions`、以及 `https` 下 `DELETE /sessions` 的 `Secure` 清除属性。
- **未测项**：`test_csrf_and_logout`、`test_audit`、`test_expiry` 实跑结果；并发双 `DELETE /sessions` 与并发 `GET /me + DELETE /sessions` 竞争；运行态 `uvicorn` stdout/stderr 日志无凭据泄露实测。

### 2.4 B0-04：越界路径、未授权迁移与失败必测阻断

- **证据位置**：
  - `eduagent-api/tools/check_scope.py`（L1-L139）
  - `eduagent-api/infra/local/verify_scope.py`（L1-L85）
  - `eduagent-api/tests/p0/test_gate.py`（L1-L46）
  - `eduagent-api/evals/gate.py`（L1-L83）
  - `eduagent-api/evals/p0/evidence.py`（L1-L75）
- **静态结论**：**本地预检与负例逻辑基本完备（未实测），但不能替代受保护 CI `--head --permit` 检查与全仓差异复核（见 `BLK-01`、`IMP-09`、`CFM-01`）**。
- **核查要点**：
  1. `tools/check_scope.py` 为 `P0.1` 定义硬上限前缀（`tests/p0/`、`evals/p0/`、`docs/tasks/P0.1/`、`modules/foundation/`、`apps/api/foundation/`、`shared/foundation/`、`infra/local/`、`contracts/examples/p0/`）、固定文件与迁移正则 `migrations/p0/p0_1_[a-z0-9_]+\.(sql|py)`；静态核对 `design.md` 的 37 个路径均落在该范围及迁移正则内。
  2. `verify_scope.py` 要求工作树干净、校验 `base` 为 `HEAD` 祖先、拒绝 `eduagent-api/` 外部路径变更（L61-L62）、拒绝篡改 `tools/check_scope.py`（L63-L64）、拒绝删除基线文件（L71-L72），用 Git blob 投影到临时仓调用原检查器。
  3. `test_gate.py` 构造 3 个负例（越界模块 `modules/materials/early.py`、未授权迁移 `migrations/p0/p0_2_unapproved.py`、失败测试 `tests/p0/test_required.py`）并在切回干净分支后复核。
  4. `evals/p0/evidence.py` `REQUIRED` 共 13 个必测样本（`B0-01`: 6、`B0-02`: 3、`B0-03`: 3、`B0-04`: 1），静态核对与 `tests/p0/` 中 `@pytest.mark.case` 装饰器一一对应；缺失观察值、未收集样本、重复/未标记测试或 `pytest` 非零退出均不会给出 `REVIEW`。
  5. **局限与缺陷**：`verify_scope.py` 不传 `--head --permit`，无法拦截“位于允许目录前缀内但不在 `design.md` 精确清单内”的文件（`CFM-01`）；未覆盖 `old migration`、篡改检查器、跨目录变更等负例测试（`CFM-01`）；重复用例虽被标 `BLOCKED`，但 `passed` 计数可能超过 `denominator`（`IMP-09`）。
- **未测项**：`test_gate.py`、`verify_scope.py --base <BASE_SHA>`、`evals.gate --stage P0 --profile offline` 实跑结果；monorepo 根目录全分支差异检查；受保护 CI 许可文件校验。

---

## 3. 独立运行、证据完整性与回退范围评估

- **独立运行性**：后端仅依赖 Python 3.12+、`uv`、`pyproject.toml`/`uv.lock` 与 PostgreSQL 16（`compose.yaml`），不引用 `eduagent-web`、Node.js、浏览器、模型 API 或后台 worker；配置通过进程环境变量传入，`.gitignore` 排除 `.env`、`artifacts/`、`*.log`。不足点：`compose.yaml` 未编排 `api` 容器，`apps/api/main.py` 在导入时即无条件调用 `Settings.load()`（缺 `DATABASE_URL` 会抛 `KeyError`）。
- **证据完整性**：**不完整（阻断签核）**。`README.md` L51、`design.md` L41 和 `evals/gate.py` L76 均引用 `eduagent-api/docs/tasks/P0.1/milestone/review.md`，但该文件在当前工作树**不存在**；本次静态审查也无 `artifacts/P0/<run-id>/{manifest.json,cases.jsonl,results.json,review.md}` 实测产物、`F0-01` 前端证据、`J0-01` 双端配对记录或 `G0` 签核。
- **回退范围**：P0.1 为首周基线，`downgrade()` 明确拒绝降级并要求保留数据库供排查；`seed` 拒绝覆盖已变更/已撤权样例，符合“不通过清空/降级/旧样例复活已撤销权限”的要求。回退操作仅限停 API 与 DB、留存卷和证据、在新隔离环境从目标提交重建；无既有线上业务数据受影响。

---

## 4. 问题与缺陷清单

### 4.1 阻断项（阻塞 G0 / CI / 实测放行 / J0-01）

| 编号 | 类别 | 位置 | 描述与最小复现 | 需要的修复 |
| --- | --- | --- | --- | --- |
| `BLK-01` | 流程/实测阻断 | 本候选 `58c0f5ff240f4a7386a1d186843593e6f833f9c9` | 本次为纯静态审查，未运行任何命令，无法验证工作树 `HEAD`/干净状态、全仓差异、`contracts/openapi.json` SHA-256（预期 `38a72d4b...`）、空库/重导、测试与评测门禁通过性。 | 由 Codex 在隔离 PostgreSQL 与完整仓库根执行第 5 节验证命令并留存原始证据；未获实测与复核前不得签发 `G0`/`CI`/`J0-01`。 |
| `BLK-02` | 证据完整性阻断 | `eduagent-api/docs/tasks/P0.1/milestone/review.md`（被 `README.md:51`、`design.md:41`、`evals/gate.py:76` 引用） | 经读取确认 `review.md` **不存在**；同时缺少运行期 `artifacts/P0/<run-id>/` 产物、`F0-01`、`J0-01` 证据。 | 在验收签核前由负责人/Codex 补齐 `docs/tasks/P0.1/milestone/review.md`（含实际命令、差异、计数、失败样本、回退确认），并归档 `artifacts/P0/<run-id>/`。 |

> **代码层阻断结论**：静态审查范围内**未发现**高危越权、跨租户泄漏、CSRF 绕过、凭据明文落库/泄漏或预建未来能力等代码层阻断缺陷（但运行态行为未验证）。

### 4.2 改进项（代码 / 契约 / 工具 / 测试健壮性）

| 编号 | 严重度 | 文件与位置 | 具体缺陷与最小复现 | 需要的修复 |
| --- | --- | --- | --- | --- |
| `IMP-01` | 中 | `eduagent-api/migrations/env.py:8-21` | `engine.dispose()` 未置于 `try...finally`。复现：在 `tests/p0/conftest.py:42-45` 进程内调用 `command.upgrade(...)` 对含非托管表的库（或迁移中途抛错的随机库 `eduagent_test_*`）执行升级；异常抛出后连接池未销毁，随后 `temporary_db` 执行 `DROP DATABASE` 将因连接占用失败（`ObjectInUse`），掩盖原异常并遗留孤儿测试库。 | 将 `engine.begin()` 与迁移逻辑包入 `try: ... finally: engine.dispose()`。 |
| `IMP-02` | 中 | `eduagent-api/shared/foundation/http.py:32`、`modules/foundation/service.py:51-52` | 对 `Origin`、`X-CSRF-Token`、`class_id` 均严格拒绝重复值，但会话 Cookie 使用 `request.cookies.get(COOKIE)`（Starlette 字典覆盖解析）。复现：向 `/me` 或 `/sessions`（POST/DELETE）发送 `Cookie: ea_session=<tok1>; ea_session=<tok2>`；服务端静默采用其中之一，不拒绝歧义凭据，且切换登录仅吊销被选中的那个会话。 | 从 `request.headers.getlist("cookie")` 显式统计 `ea_session` 出现次数，出现多于 1 个时拒绝（如返回 401/403，需确认状态码语义）并补充测试。 |
| `IMP-03` | 中 | `eduagent-api/modules/foundation/service.py:115-116` | `topics()` 对所有 404 拒绝统一记录内部审计 `reason_code="NO_ACTIVE_MEMBERSHIP_FOR_TARGET"`，未按联调手册第 3 节区分内部真实原因。复现：分别以“跨班 `a2`”、“跨租户 `other/b1`”、“已撤权 `learner-a`”请求 `GET /courses/{id}/topics`，`audit_event.reason_code` 完全相同，排查时无法直接区分。 | 外部 HTTP 响应保持完全一致的 `404 NOT_FOUND`；仅在内部 `audit_event.reason_code` 区分不存在目标、非本人班级/租户、历史/撤权或未生效成员等原因（不泄露至响应体）。 |
| `IMP-04` | 低-中 | `eduagent-api/shared/foundation/http.py:88-94`、`apps/api/foundation/router.py:18,28,36,44` | `check_params()` 与 FastAPI 参数校验均在 `authenticate()` 之前运行。复现：(1) 已登录 `learner-a` 请求 `GET /courses/db/topics?class_id=a1&tenant_id=B` 或 `GET /courses/db/topics?class_id=`，返回 `422`，但 `audit_event` 中 `tenant_id`/`actor_id` 为 `NULL`、`object_ref` 为 `session`；(2) 未登录请求 `GET /me?x=1` 返回 `422` 而非 `401`。 | 建议在 422 审计路径中尽量安全关联已验证会话（或至少确认 `422` 优先于 `401` 的预期并在契约中说明）；同时防御性处理 `invalid_fields()`（`http.py:47`）中 `loc` 为空的边界。 |
| `IMP-05` | 低 | `eduagent-api/apps/api/foundation/schemas.py:17-18,56-64`、`router.py:20-21,46-47`、`contracts/openapi.json`、`contracts/examples/p0/{login,logout}.json` | OpenAPI 描述精确度不足：`Receipt.ok` 未在 `required` 中；错误响应 schema 未声明 `Cache-Control: no-store`（实际中间件对全响应设置）；`Set-Cookie` 未标 `required: true` 且样例未说明；`Origin`/`X-CSRF-Token` 标 `required: true` 但缺失时返回 `403` 而非 `422`；代码生成 `SameSite=lax` 与 OpenAPI 描述 `SameSite=Lax` 大小写不同。 | **勿原地覆盖已冻结的 `0.1.0-rc.1`**。可在下一契约修订时（或经联调确认升版后）去掉 `Receipt.ok` 默认值、补齐错误响应 `Cache-Control` 与 `Set-Cookie` required、并在接口描述明确缺失头返回 403。 |
| `IMP-06` | 低 | `eduagent-api/modules/foundation/service.py:51-52` | 已有会话时调 `POST /sessions` 切换账号会吊销旧账号会话，但 `audit_event` 仅写入新账号的 `createSession allow`，无旧账号会话被吊销的审计记录。复现：先登 `learner-a` 再同 Cookie 登 `teacher-a`，查询 `audit_event` 无法看出 `learner-a` 会话在此时被切换吊销。 | 在不泄漏令牌的前提下，增加单独审计记录或理由说明旧会话因重登/切换被吊销（注意 `trace_id` 唯一约束，若多条审计需调整方案或另建事件结构，须评估迁移成本）。 |
| `IMP-07` | 低 | `eduagent-api/shared/foundation/config.py:17-33`、`shared/foundation/http.py:71-74` | `require_sandbox()` 未阻断 `PGHOSTADDR`/`PGSERVICE`/`PGOPTIONS` 等 `libpq` 环境变量覆盖；`load()` 允许 `DEMO_ORIGIN=http://127.0.0.1:`（空端口）；`http.py` 捕获 `500`/`503` 时不输出任何仅含 `trace_id` 与错误类型的服务端日志，故障定位成本偏高。 | 在 `connect()` 或 `require_sandbox()` 中校验/清除相关 `PG*` 覆盖环境变量并要求 `site.port` 合法；在 `500`/`503` 分支仅记录 `trace_id`、错误码和异常类名（禁录请求头/Cookie/体/参数）。 |
| `IMP-08` | 低 | `eduagent-api/migrations/env.py:13-17`、`migrations/p0/p0_1_foundation.py:11,25-33`、`compose.yaml:3` | `env.py` 仅检查 `public` 表的 `pg_tables`（未覆盖视图/序列或空 `alembic_version`）；`btree_gist` 依赖数据库建扩展权限；`session` 缺 `CHECK (expires_at > created_at)` 与 `CHECK (revoked_at IS NULL OR revoked_at >= created_at)`；`compose.yaml` 的 `postgres:16-alpine` 未固定 digest。 | 追加非破坏性约束与权限说明文档，视后续规范固定镜像 digest；切勿改写已应用的 `p0_1_foundation.py`（若需变更走新追加迁移）。 |
| `IMP-09` | 低 | `eduagent-api/evals/gate.py:41,47,57`、`evals/p0/evidence.py:27-33,62`、`infra/local/verify_scope.py:58,75`、`modules/foundation/fixtures.py:67`、`tests/p0/test_database.py:13,109-110`、`tests/p0/test_sessions.py:126` | 多处工程细节：`evals/gate.py` 缺 `BASE_SHA` 报裸 `KeyError`、`demo=False` 报 `AttributeError`、未记录 `pydantic`/`starlette`/`httpx`/`jsonschema` 版本且未直接比对 `schema_bytes(app)`；`evidence.py` 遇到重复 `@pytest.mark.case` 时虽标 `BLOCKED` 但 `passed` 可能大于 `denominator`；`verify_scope.py` 未校验 `base` 为完整 SHA；`fixtures.py` 使用无列名 `INSERT`；`test_database.py` `from conftest import migrate` 及 `proc.wait` 超时未 `kill()`；`test_sessions.py:126` `UPDATE` 未限定 `tenant_id='A'`；`service.py:105` 哈希 `object_ref` 建议在文档给出重算对账公式；`service.py:65`（`clock_timestamp()`）与 L97/L112（`statement_timestamp()`）并发撤权窗口语义略有差异。 | 按优先级分批在后续任务或本轮收尾修复中完善，避免扩大本次 P0.1 变更面。 |

### 4.3 待人工确认项

| 编号 | 事项 | 说明 |
| --- | --- | --- |
| `CFM-01` | B0-04 受保护 CI 与精确白名单 | `verify_scope.py` 仅运行无 `--head --permit` 的 `LOCAL_PRECHECK_ONLY`，不能拦截允许目录前缀内但不在 `design.md` 清单内的额外文件；`test_gate.py` 也未测试 `old migration`、修改 `tools/check_scope.py` 与跨子目录改动。须由 Codex 与负责人核查全仓差异及 CI 许可机制。 |
| `CFM-02` | B0-01 “重启”验收口径 | `compose.yaml` 仅含 `db` 服务，`test_restart` 仅重启本机 `uvicorn` 子进程，未覆盖 PostgreSQL 容器重启。需确认是否要求额外补充 `docker compose restart db` 验证。 |
| `CFM-03` | OpenAPI 字节冻结与 `IMP-05` 决策 | 确认 `contracts/openapi.json` 实际 SHA-256 与外部发布清单及 `README.md` 记载值一致；确认 `IMP-05` 的 OpenAPI 精确度问题是否保持 `0.1.0-rc.1` 冻结、留待下阶段契约升版处理。 |
| `CFM-04` | B0-03 边界行为与测试补强 | 确认 404/405 未匹配路由不入 `audit_event`、`422` 先于 `401` 是否符合预期；建议确认是否补充同账号在线 `role` 变更（`learner <-> teacher`）、过期会话带有效 CSRF 调 `DELETE /sessions` 及 `https` 下 `DELETE /sessions` 清除 Cookie `Secure` 属性的测试。 |
| `CFM-05` | 里程碑文档与联调签核顺序 | 确认 `review.md` 与 `recheck.md` 是否按设计在本次静态审查与 Codex 实测后补齐；`F0-01`、`J0-01`（真实浏览器双会话配对）与 `G0` 签核仍待独立完成。 |
| `CFM-06` | 清单外文件枚举盲区 | 因本次严禁执行终端命令，无法列举工作树是否存在清单外文件或未跟踪文件，须由 Codex 通过 Git 状态检查兜底。 |

---

## 5. 未测项汇总（交由 Codex 复核执行）

本次 AGY 审查未执行任何命令，以下全部为**未测项**：

1. Git 核验：确认工作树 `HEAD` 为 `58c0f5ff240f4a7386a1d186843593e6f833f9c9`、工作树干净、仅新增本报告文件、以及 monorepo 根目录相对基线的全量差异无越界。
2. 契约字节核验：运行 `uv run --frozen python -m infra.local.export` 并独立核对 `contracts/openapi.json` 原始字节 SHA-256 是否等于 `38a72d4b4f62b2ae7959fee4349f110620906aab498f25ee4e2b37d9cb88092a`。
3. 数据库与服务生命周期：专用空库执行 `docker compose up -d --wait db`、`uv run --frozen alembic upgrade head`（两次）、`uv run --frozen python -m apps.api.seed --profile demo`（两次）、以及 PostgreSQL 容器重启后会话与数据持久性核验；DB 停止/不可达时 `/health/ready` 与业务接口 503 核验。
4. 自动化测试与门禁：在隔离本机 PostgreSQL 执行：
   - `uv run --frozen python -m pytest -q tests/p0`
   - `uv run --frozen python -m evals.gate --stage P0 --profile offline --out artifacts/P0/<new-run-id>`
   - `uv run --frozen python -m infra.local.verify_scope --base a89b1de586944c780e405aa5b5361bb4d9f667a3`
5. 额外负例与并发验证：重复 `ea_session` Cookie、同账号 `role` 在线变更、过期会话+有效 CSRF 调 `DELETE /sessions`、并发双 `DELETE /sessions`、并发 `topic_dependency` 插环（含 `REPEATABLE READ`）、以及运行期 `uvicorn` 标准输出/错误日志不含 Cookie/CSRF 凭据核查。
6. 联合与签核（超出 P0.1 后端静态审查范围）：`F0-01`、`J0-01`（真实浏览器双会话同名课程切班与撤权对账）、受保护 CI `--head --permit` 与 `G0` 签核。

---

## 6. 变更与合规说明

- **变更文件**：仅新建 `eduagent-api/docs/tasks/P0.1/milestone/antigravity.md`。
- **禁止项遵守情况**：未修改任何源码、迁移、契约、测试、配置文件或受禁目录文件；未执行任何终端命令；未修改 Git 状态、未提交/推送/合并/清理；未嵌套委派子代理；未访问外部服务、机密或私有日志。
