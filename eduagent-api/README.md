# EduAgent API · P0.1

本地演示使用 Python 3.12、uv、Docker Compose 和 PostgreSQL 16。命令在本目录执行，不依赖浏览器、Node、模型或 worker。只用新建的专用样例卷。不要指向现有业务库。

## 启动

在同一个 PowerShell 窗口设置临时凭据。项目名与密码在重启、再次运行和第二个终端中要保持一致。已有卷不应换密码。下列随机值仅供首次新建使用。

```powershell
uv sync --frozen --python 3.12
$env:APP_ENV = 'demo'
$env:COMPOSE_PROJECT_NAME = 'eduagent-demo-local'
$env:POSTGRES_PASSWORD = (uv run --frozen python -c "import secrets; print(secrets.token_hex(24))")
$env:DATABASE_URL = "postgresql+psycopg://eduagent:$($env:POSTGRES_PASSWORD)@127.0.0.1:55432/eduagent_demo"
$env:DEMO_ORIGIN = 'http://127.0.0.1:5173'
docker compose up -d --wait db
uv run --frozen alembic upgrade head
uv run --frozen python -m apps.api.seed --profile demo
uv run --frozen python -m infra.local.export
uv run --frozen uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

其他 shell 按 `.env.example` 在进程中设置变量。应用读取环境，勿将真实口令写入仓库。只允许回环地址的专用演示或随机测试库。进程使用 `GET /health/live` 探活，`GET /health/ready` 核对连接与迁移头。演示配置只限本机，部署身份接入不在本期范围。

数据库角色需要在专用演示库安装 btree_gist 的权限。配置拒绝 PGHOSTADDR、PGSERVICE、PGSERVICEFILE 和 PGOPTIONS 覆盖。未获授权的环境不运行迁移。

## 联调候选

| 操作 | 用法 |
| --- | --- |
| POST /sessions | 请求体 `{"demo_account":"learner-a"}`，Origin 与 DEMO_ORIGIN 完全一致，自动保存 HttpOnly Cookie |
| GET /me | 读取当前账号、可用班级、角色、权限版本和内存中的 csrf_token |
| GET /courses/db/topics?class_id=a1 | 按有效成员关系返回知识点和前置项。跨班使用 404 |
| DELETE /sessions | 带当前 Cookie 和 X-CSRF-Token，成功后清除 Cookie，旧凭据返回 401 |

租户 A 的 `learner-a`、`peer-a`、`teacher-a` 属于甲班 a1，`learner-a2`、`teacher-a2` 属于乙班 a2，`switch-a` 可切两班。`former` 与 `unassigned` 当前没有成员权限。租户 B 的 `learner-b`、`teacher-b` 使用相同的 db/a1 编号，`learner-b2` 和 `teacher-b2` 使用 other/b1。全部为虚构身份。

唯一契约源为 [openapi.json](contracts/openapi.json)，版本 `0.1.0-rc.1`，SHA-256 为 `38a72d4b4f62b2ae7959fee4349f110620906aab498f25ee4e2b37d9cb88092a`。按原始字节比对，禁止格式化或覆盖。每个操作的成功、拒绝样例见 [p0](contracts/examples/p0/)。样例中的 as 表示先以该账号登录，令牌占位仅供说明。API 不加 /api 或 /v1 前缀。

登录和退出成功回执都是 `{"ok":true}`，均携带 Set-Cookie。缺少 Origin 或已登录时缺少 CSRF 头会返回 403。会话无效或有多个同名会话 Cookie 时先返回 401。所有 HTTP 响应都带 `Cache-Control: no-store` 和 `X-Trace-Id`。未匹配到业务操作的 404、405 只有请求追踪号，不记录用户提交的路径。服务故障日志只保留错误类型、代码与追踪号。

### J0-01 的单独样例

在**另一个全新专用空库**完成迁移后，首次导入改用 `uv run --frozen python -m apps.api.seed --profile joint`。应用环境仍为 `APP_ENV=demo`。该样例版本为 `p0-joint-1`，共 13 个账号和 14 条成员区间。默认 `p0-demo-1` 仍是 12 个账号和 12 条成员区间。两种样例禁止相互覆盖。撤权后不能靠重新导入恢复权限。

| 交接参数 | 合成值 |
| --- | --- |
| P0_LEARNER / P0_TEACHER | `switch-a` / `switch-teacher-a` |
| P0_CLASS_A / P0_CLASS_B | `甲班` / `乙班` |
| P0_MARKER_A / P0_MARKER_B | `A1` / `A2` |

两个独立会话先各自访问 db/a1 和 db/a2。测试库只结束租户 A 下 switch-teacher-a 的 a2 成员区间并提升权限修订。教师重放 a2 应得 404，重新读取身份只剩 a1。教师 a1、学员 a2 仍为 200。用 X-Trace-Id 关联 audit_event，教师拒绝原因应为 MEMBERSHIP_ENDED。服务没有撤权 HTTP 入口。测试中的数据变更只作用于一次性隔离库。正式配对还需要受信版本、契约锁、两个固定提交和实际浏览器记录。

## 复核和回退

停止 Uvicorn 后保留同一终端配置。测试角色需要在专用本机集群创建临时数据库的权限。每次只清理测试进程刚创建的随机库。验收命令要求干净的候选提交、可解析基线和新的运行目录。

```powershell
$env:BASE_SHA = 'a89b1de586944c780e405aa5b5361bb4d9f667a3'
uv run --frozen python -m pytest -q tests/p0
uv run --frozen python -m infra.local.verify_scope --base $env:BASE_SHA
$runId = [guid]::NewGuid().ToString('N')
uv run --frozen python -m evals.gate --stage P0 --profile offline --out "artifacts/P0/$runId"
docker compose stop db
```

范围复核将基线和候选中的后端 Git 对象投影到临时仓，调用未改动的检查器。它不能签发正式许可。评测使用真实 PostgreSQL，真实 Uvicorn 重启和应用内 HTTP 测试客户端。记录不包含 Cookie 或 CSRF 值。详情见 [设计](docs/tasks/P0.1/milestone/design.md) 和 [验收记录](docs/tasks/P0.1/milestone/review.md)。

无上一版应用可回退。先停 API 和数据库并保存证据及卷，按需从目标提交独立检出后端，在全新的演示环境重建。不要清空、降级或用旧样例复活已撤销的权限。若现有样例已变化，导入会拒绝覆盖。使用原卷排查或改用新的隔离项目。
