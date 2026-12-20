# P0.1 身份、课程和契约

## 实施前边界

2026-12-20，dev/backend，治理基线 `a89b1de586944c780e405aa5b5361bb4d9f667a3`。首周无上周迁移、业务契约或门禁。项目负责人在会话中批准下列本地候选文件、分步本地提交和临时仓负例，允许 Antigravity 只读核验合成身份与迁移并写专项报告。范围以本清单和原检查器的交集为限。该清单没有 CI 签发效力。前端、规则、计划和联调签核保持原状。

- `README.md`
- `.env.example`
- `.gitignore`
- `pyproject.toml`
- `uv.lock`
- `compose.yaml`
- `alembic.ini`
- `migrations/env.py`
- `migrations/p0/p0_1_foundation.py`
- `apps/api/main.py`
- `apps/api/routes.py`
- `apps/api/seed.py`
- `apps/api/foundation/router.py`
- `apps/api/foundation/schemas.py`
- `shared/foundation/config.py`
- `shared/foundation/database.py`
- `shared/foundation/http.py`
- `modules/foundation/service.py`
- `modules/foundation/fixtures.py`
- `contracts/openapi.json`
- `contracts/examples/p0/login.json`
- `contracts/examples/p0/me.json`
- `contracts/examples/p0/logout.json`
- `contracts/examples/p0/topics.json`
- `infra/local/export.py`
- `infra/local/verify_scope.py`
- `tests/p0/conftest.py`
- `tests/p0/test_sessions.py`
- `tests/p0/test_database.py`
- `tests/p0/test_contract.py`
- `tests/p0/test_gate.py`
- `evals/gate.py`
- `evals/p0/evidence.py`
- `docs/tasks/P0.1/milestone/design.md`
- `docs/tasks/P0.1/milestone/review.md`
- `docs/tasks/P0.1/milestone/antigravity.md`
- `docs/tasks/P0.1/milestone/recheck.md`

## 首条反例与验收顺序

1. B0-02/03。学员先看本租户甲班，改用同名乙班、另租户课程，再撤销甲班成员关系并重放原请求。只允许第一次读到知识点，其他响应一律 404，审计按追踪号给出拒绝原因。重复用旧 Cookie 不得恢复授权。另测登录来源、角色伪造、过期、两会话互换 CSRF 和退出。
2. B0-01。先在本机专用空库测试 Alembic 初始化、二次升级与再次导入，再实现会话写入。保留成员历史，复合外键隔离租户。按租户、班级和账号排除区间重叠。同课程知识点禁止跨域依赖与循环。
3. 只登记 POST /sessions、GET /me、GET /courses/{id}/topics?class_id=… 和 DELETE /sessions。演示登录须校验 Origin。身份来自 HttpOnly Cookie，退出要求会话绑定的 X-CSRF-Token。会话按专用规则处理，本周没有要求 Idempotency-Key 的业务写操作。服务端逐次核验权限，读请求只追加审计，成功写入和审计同事务。错误体与 X-Trace-Id 一致。
4. 核对运行服务、OpenAPI 3.1 原始字节与四组正反例。B0-04 在临时仓运行原检查器，分别引入越界文件、未授权迁移和失败测试，核对非零退出并复核干净候选。实际 Git 根还包含其他目录，必须另查整个分支差异。
5. 固定候选后交给 AGY 独立复核，发现问题先复现再修复。J0-01 需要真实浏览器配对，业务分支不签发 G0。缺少门禁不自动开 P1。禁止向量、模型、业务表、worker 与前端代码。
