# P0.1 后端独立复验报告（Antigravity / p0becheck）

> **效力与边界声明**：本报告为纯静态只读源码复验记录，未执行任何命令、Git、数据库、服务或外网操作，未读前端与敏感信息，严禁作为 `PASS`、`G0`、`J0-01` 或受保护 CI 放行依据。所有运行态断言均保持待独立实测，不将 `review.md` 的结果转述写作本轮实测。

## 一、基线与审阅依据

- **候选与基线**：本轮协作契约指定候选为 `2f42c2fdfac59490f8c97ee77b37529e1676a193`（未以 Git 校验工作树 `HEAD`）；文档记载治理基线 `a89b1de586944c780e405aa5b5361bb4d9f667a3`，首审参照 `58c0f5ff240f4a7386a1d186843593e6f833f9c9`，`docs/tasks/P0.1/milestone/review.md` 记录 `21-candidate` 对应代码提交 `adc68b3342d46ae4822d3fc2c6d5a8e06e80edf6`（新增文档提交与前次跑测提交存在父子演进关系，需 Codex 复核全量 diff 并对最终候选重跑）。
- **审阅标准**：BE01–BE04 未随 Git 检出，按 `eduagent-api/AGENTS.md`、根目录 `EduAgent_接口契约与联调手册.md` 及本契约 B0-01 至 B0-04 断言，独立审阅全部后端源码、迁移、测试、评测、冻结契约 `0.1.0-rc.1`（OpenAPI `3.1.0` 及四组八例），再对照 `design.md`、`review.md`、`antigravity.md`。加上本报告共 37 个后端路径，未超出上限。

## 二、首审 BLK / IMP 与五大重点处置核对

| 项目 | 首审问题 | 当前源码与测试处置核对 | 状态 |
| --- | --- | --- | --- |
| `BLK-01` | 缺独立实测与全仓校验 | 本轮仍为纯静态复验；`review.md` 记录的是旧代码提交本地忽略目录产物，不可代验 | **未解除（外部阻断）** |
| `BLK-02` | `review.md` 缺失及产物/联调缺口 | `docs/tasks/P0.1/milestone/review.md` 已补齐；运行产物与 `F0-01`/`J0-01`/`G0` 仍缺 | **文档已补，流程阻断** |
| `IMP-01` | 迁移异常未释放连接池 | `migrations/env.py` 已将迁移逻辑包入 `try...finally: engine.dispose()`；`test_database.py` `test_migration_cleanup` 已验证 | **已处置** |
| `IMP-02` | 重复 `ea_session` Cookie 未拒 | `shared/foundation/http.py` `transaction()` 显式遍历 `request.headers.getlist("cookie")` 并按 `;` 拆分计数，`len > 1` 统一抛 `401 INVALID_SESSION`（`AMBIGUOUS_SESSION`）；`test_sessions.py` `test_ambiguous_cookie` 覆盖单头与多头场景 | **已处置** |
| `IMP-03` | 404 内部审计原因未细分 | `modules/foundation/service.py` `Access.topics()` 外部仍统一 `404 NOT_FOUND`，内部仅查本租户并细分 `NOT_CLASS_MEMBER`、`MEMBERSHIP_PENDING`、`MEMBERSHIP_ENDED`、`TARGET_NOT_IN_TENANT`；`test_class_and_tenant_replay` 验证其中三类 | **已处置** |
| `IMP-04` | 422 先于 401 且缺 `actor_id` | `http.py` `transaction()` 捕获 `InvalidInput` 时对非 `createSession` 先执行 `access.authenticate()`，未登录转 `401`，已登录保留 `tenant_id`/`actor_id` 审计；`invalid_fields()` 已兜底空 `loc`；`test_identity_audit` 已覆盖 | **已处置** |
| `IMP-05` | OpenAPI 精度小瑕疵 | 遵循首审“勿覆盖已冻结 `0.1.0-rc.1`”建议保持冻结未改 | **按冻结延后** |
| `IMP-06` | 切换登录未审计旧会话轮换 | `service.py` `Access.login()` 吊销旧会话后置 `outcome="SESSION_ROTATED"`、`object_ref="previous-actor/<sha256[:24]>"`，不改原迁移；`test_identity_audit` 断言理由码 | **已处置** |
| `IMP-07` | `PG*` 覆盖、空端口、500/503 缺日志 | `shared/foundation/config.py` `load()` 拦截空端口/`:0`/非法端口，`require_sandbox()` 拒绝 `PGHOSTADDR`/`PGSERVICE`/`PGSERVICEFILE`/`PGOPTIONS`；`http.py` 503/500 仅录 `trace_id` 与异常类名；`test_sandbox_configuration` 覆盖主要项 | **已处置** |
| `IMP-08` | `env.py` 仅查表与权限文档 | `migrations/env.py` 改查 `pg_class` 六类关系对象且拒绝空 `alembic_version`；`README.md` 补明 `btree_gist` 权限；原迁移 `p0_1_foundation.py` 未改 | **核心已处置** |
| `IMP-09` | 工具/评测/锁等待/测试细节 | `evals/gate.py` 补全 `BASE_SHA`/`APP_ENV` 校验、全量依赖版本与 `schema_bytes` 比对；`fixtures.py` 改为显式列名；`verify_scope.py` 校验完整 SHA；`test_database.py` 超时后 `kill()`；`test_sessions.py` 补齐 `tenant_id` 限定、在线 `role` 变更、过期带 CSRF 注销与 HTTPS 清除 `Secure`；`test_gate.py` 扩至 6 类负例；等待撤权与逐例证据见下 | **核心已处置** |

### 五项重点专项源码核验

1. **等待撤权**：`service.py` `Access.authenticate()` 对 `session` 加 `FOR SHARE` 并调用 `_session_time()`（`clock_timestamp()`）；`Access._memberships()` 在 `FOR SHARE OF m, k` 获锁后再次调用 `now = self._session_time(expires_at)`，统一按获锁后的单一数据库时刻校验会话到期与 `[valid_from, valid_until)` 半开区间，彻底消除 PostgreSQL `statement_timestamp()` 在锁等待前固化导致的越权放行窗口。`test_sessions.py` `test_membership_recheck_after_lock` 用 `FOR UPDATE` 占锁并轮询 `pg_locks` 确认两读请求均进入阻塞后再提交 `clock_timestamp()` 撤权，无单纯 `sleep` 假通过风险。
2. **审计故障回滚**：`http.py` `transaction()` 采用外层 `engine.begin()` 包裹内层保存点 `db.begin_nested()` 及 `access.audit()`。`Denied` 仅回滚保存点并提交拒绝审计；若 `access.audit()` 抛出 `SQLAlchemyError`，外层事务整笔回滚（同时撤销 `_revoke()` 与新 `INSERT INTO session`），`router.py` 不会到达 `set_cookie()`/`delete_cookie()`，中间件返回 `503 DEPENDENCY_UNAVAILABLE`（`retryable: true`）。`test_sessions.py` `test_audit_rollback` 用真实 `CHECK` 约束阻断写入并核验 0 轮换、0 撤销、无 `Set-Cookie`。
3. **重复 Cookie**：`http.py` `transaction()` 在 `yield access` 前检测多同名 `ea_session`（单头分号分隔与多 `Cookie` 头均拦截），早于业务写与 `RequestValidationError` 422，保证 `POST/DELETE /sessions`、`GET /me`、`GET /courses/{id}/topics` 统一 `401` 且原会话不变。
4. **样例隔离**：`fixtures.py` 保留默认 `demo`（`p0-demo-1`，12 账号、12 成员区间），单列 `joint`（`p0-joint-1`，仅追加 `switch-teacher-a` 双班，共 13 账号、14 成员区间），未改动任何原演示教师权限或路由；`apps/api/seed.py` 强制显式 `--profile`；`populate()` 锁 `tenant` 并比对 7 张样例表精确集合，双向混用与撤权后重导均抛异常拒绝。`test_database.py` `test_paired_classes` 在独立空库验证双角色切班、单班撤权隔离与防覆盖。
5. **逐例遗漏**：`evals/p0/evidence.py` 预建 `REQUIRED` 全部 21 项（8/4/7/2），与 `tests/p0/` 21 个 `@pytest.mark.case` 一一对应。未收集与被筛选分别留存 `NOT_RUN` 行于 `cases.jsonl` 并计入 `missing`/`unexecuted`，重复或未登记用例记入 `invalid` 不得抬高通过数，缺失 `actual` 降级 `BLOCKED`，`denominator` 恒为 21；`evals/gate.py` 仅在完全满足且前后工作树干净时输出 `REVIEW`（从不自签 `PASS`），并显式列出 `pending: ["protected scope", "F0-01", "J0-01", "G0"]`。`test_gate.py` `test_incomplete_evidence` 已覆盖漏测与重复登记。

## 三、分组源码证据与未覆盖项

- **B0-01（隔离重建、防接管、重启与契约，8 例）**
  - **证据**：`shared/foundation/config.py`（`Settings.load`/`require_sandbox`）、`database.py`（`connect`/`check_database`）、`migrations/env.py`、`migrations/p0/p0_1_foundation.py`（9 表、`btree_gist`、`enforce_dag`、`prevent_audit_change`、禁降级）、`modules/foundation/fixtures.py`、`apps/api/seed.py`、`main.py`（`create_app`/探针）、`routes.py`、`foundation/router.py`、`schemas.py`、`infra/local/export.py`（`schema_bytes`）、`contracts/openapi.json`、`contracts/examples/p0/{login,me,logout,topics}.json`、`test_database.py`（6 例：`test_migration_and_seed`/`test_seed_guard`/`test_constraints`/`test_restart`/`test_migration_cleanup`/`test_sandbox_configuration`）、`test_contract.py`（2 例：`test_contract`/`test_readiness`）。
  - **未覆盖项**：`test_sandbox_configuration` 未列入 `PGSERVICEFILE`；`test_migration_cleanup` 未测视图/序列及空 `alembic_version`；`test_constraints` 未显式测 `DELETE FROM audit_event`；`test_restart` 仅重启 `uvicorn`，未覆盖 PostgreSQL 容器重启及真实停库 503 恢复；`export.py` 原始字节与 SHA-256 及无额外未来模块/依赖待 Codex 实测。
- **B0-02（同号隔离、防伪造与双班样例，4 例）**
  - **证据**：`modules/foundation/service.py`（`Access.login`/`_memberships`/`topics`）、`apps/api/foundation/router.py`、`schemas.py`（`Strict` `extra="forbid"`）、`shared/foundation/http.py`（`check_params`/`invalid_fields`）、`modules/foundation/fixtures.py`（`demo`/`joint`）、`test_sessions.py`（3 例：`test_class_and_tenant_replay`/`test_origin_and_impersonation`/`test_matrix`）、`test_database.py`（1 例：`test_paired_classes`）。
  - **未覆盖项**：未显式在 `demo` 库以 `switch-teacher-a` 登录断言 `401`；未测 `seed.py` CLI 非法 `--profile`；`topics()` 的 `MEMBERSHIP_PENDING` 分支无专项用例。
- **B0-03（逐请求复核、撤权重放、事务回滚与审计追踪，7 例）**
  - **证据**：`modules/foundation/service.py`（`Access.authenticate`/`_session_time`/`_revoke`/`logout`/`_memberships`/`topics`）、`shared/foundation/http.py`（`transaction`/`install_http`）、`apps/api/foundation/router.py`（`create_session`/`delete_session`）、`test_sessions.py`（7 例：`test_membership_recheck_after_lock`/`test_audit_rollback`/`test_csrf_and_logout`/`test_audit`/`test_expiry`/`test_ambiguous_cookie`/`test_identity_audit`）。
  - **未覆盖项**：锁等待期间会话自身到期分支（代码已复核 `_session_time`）无测试；`test_ambiguous_cookie` 未覆盖 `GET /courses/{id}/topics` 入口、未断言 `AMBIGUOUS_SESSION` 审计及 `POST` 无 `Set-Cookie`；`test_identity_audit` 未校验 `previous-actor/` `object_ref`；`tests/p0` 未含并发双注销或读/注销竞态及 500/503 脱敏日志捕获断言。
- **B0-04（越界与漏测阻断、预检与签核分离，2 例）**
  - **证据**：`tools/check_scope.py`（`scope`/`check`）、`infra/local/verify_scope.py`（`snapshot`/`project`）、`evals/gate.py`（`main`）、`evals/p0/evidence.py`（`REQUIRED`/`Evidence`）、`test_gate.py`（2 例：`test_incomplete_evidence`/`test_negative_controls`）。
  - **未覆盖项**：`test_incomplete_evidence` 未直接断言 `pytest_deselected`、`missing observation` 与 `teardown` 失败分支；`verify_scope.py` 仅输出 `LOCAL_PRECHECK_ONLY`，不含 `--head --permit` 精确白名单校验；全仓 diff 与 `tools/check_scope.py` 未被篡改待 Codex 实测。

## 四、复验结论与后续事项

### 1. 本轮代码是否需要返工

**结论：本轮后端源码无需返工。** 经独立对照源码与测试，首审代码级问题及等待撤权、审计故障回滚、重复 Cookie、样例隔离、逐例遗漏五项重点均已按最小差异与冻结契约原则落地，未发现可绕过权限、泄漏凭据、破坏事务原子性或越界引入未来能力的实现缺陷。

### 2. 外部流程阻断（含仍待独立实测的条件）

1. **最终候选实测阻断**：本轮未执行任何命令，且 `review.md` 仅记载提交 `adc68b33` 上的本地产物，不能替代最终候选 `2f42c2fdfac59490f8c97ee77b37529e1676a193`（及并入本报告后的最终提交）的独立实测。须由 Codex 在隔离 PostgreSQL 16 执行 `uv run --frozen python -m pytest -q tests/p0`、`uv run --frozen python -m infra.local.export`、`uv run --frozen python -m infra.local.verify_scope --base a89b1de586944c780e405aa5b5361bb4d9f667a3` 及 `uv run --frozen python -m evals.gate --stage P0 --profile offline --out artifacts/P0/<new-run-id>`，并核对 `git status`、全仓 diff、37 文件上限、冻结契约字节与真实 HTTP 重启/停库恢复。
2. **受保护范围检查阻断**：当前仓库根位于后端上一级且缺少外部 CI 签发的精确 `--permit`，本地投影预检不能替代受保护 CI。
3. **跨仓与门禁阻断**：`F0-01`、`J0-01`（真实双浏览器同名课程切班撤权对账）与 `G0` 均保持 `BLOCKED`，`live`/`candidate` 为 `NOT_RUN`。此外 `review.md` 提及的前端静态契约字段与 404/403 消费差异属跨仓联调核对项，须在前端许可范围内以冻结镜像对齐，严禁后端私改已冻结 `0.1.0-rc.1`。

### 3. 非阻断建议

- 后续收尾或回归阶段可补齐上述少量边界断言（`PGSERVICEFILE`、`MEMBERSHIP_PENDING`、锁等待会话超时、`readTopics` 重复 Cookie 与 `AMBIGUOUS_SESSION` 审计、`demo` 库拒登 `switch-teacher-a`、`Evidence` `deselected`/缺观测/teardown 失败分支、500/503 脱敏日志验证）。
- `IMP-05` 契约描述精度留待后续契约升版一并修正；`evals/gate.py` 后续可在 `manifest.json` 实读库内 `fixture_version` 并在退出前显式 `dispose()`；`compose.yaml` 后续可视规范固定镜像摘要。
