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

## 实现和取舍

### 请求从哪里获得权限

FastAPI 的 routes 注册表只装配已完成的 foundation 路由，演示配置关闭时不注册登录。Pydantic 拒绝附加身份字段。签入用服务器上的合成账号名取出租户和账号，生成随机会话凭据，库中只留摘要。CSRF 由当前会话凭据派生，服务端用常量时间比较，退出在行锁下执行。再次登录会轮换凭据。当前只支持本机演示，正式身份提供方尚未接入。

所有业务请求先检查实际数据库与迁移头。HTTP 层负责生成追踪号、统一异常响应和事务边界。领域用例先在保存点中读取或变更，拒绝时回滚保存点再追加拒绝审计。成功写入和审计在外层一起提交。只有提交成功后，路由才设置或删除 Cookie。数据库故障返回 503，调用方须重新查询实际会话状态。审计表阻止常规更新、删除和清空，服务不写完整载荷。

### 为什么同名同号也能隔离

租户 A 与 B 都有 db/a1，账号从会话确定租户。GET /me 通过有效成员区间取角色、权限修订与班名。知识点读取同时匹配租户、账号、课程、班级和半开时间区间，事务持有成员行共享锁。不可见组合统一返回 404，审计记录拒绝原因与目标摘要。知识点按课程内编号唯一，依赖两端有同租户同课程同班级复合外键。递归查询检查环，课程行串行化并发依赖变更。btree_gist 用于排除重叠成员区间。

### 数据与契约如何重建

迁移环境发现已存在的阶段目录。种子注册表只含合成数据，重跑比较冻结样例，遇到额外表或变化过的成员关系拒绝覆盖。每条数据库测试从隔离的已迁移模板克隆独立库，空库测试直接从 template0 建库。用户指定的演示库保留。正式升级应先证明与上一可用制品兼容，P0 尚无该制品。

唯一契约源由应用实际路由导出，JSON 采用 UTF-8、对象键排序、单行且无尾换行，避免 Windows 检出转换改变摘要。正反例在测试中回放，校验响应状态、追踪头、模式和关键值。开放业务接口以外只有进程存活与就绪探针。评测逐例记录观测值，保留缺失分母，禁止复用运行目录。

## 复验前的实施清单

本轮从 `6a2f338f31cf416154d00b2da62e767d44ec1ab5` 续做。治理基线仍为首节所列提交。用户确认沿用 37 文件上限，允许分步本地提交。首轮材料的原样存档点为 `b3a3a30`。本轮按下面的顺序验证，每次只写对应的后端文件。

1. **撤权与事务**。先在 `tests/p0/test_sessions.py` 用独立连接占有成员行，令身份或知识点查询等待，随后结束该成员区间并提交。获锁后不应返回已撤销的身份或内容。若复现，在 `modules/foundation/service.py` 修正授权时点。另以真实数据库拒绝审计写入，验证会话轮换和注销随事务回滚。拒绝和故障均不得发出新 Cookie。
2. **联调样例**。在 `tests/p0/test_database.py` 验证两种角色都能在同名课程的甲乙班切换，撤销一班后旧请求失效。现有演示数据仅学员能切双班。用 `apps/api/seed.py` 与 `modules/foundation/fixtures.py` 增加显式选择的独立合成样例，限定空库首次导入。原演示数据、教师权限和契约保持原样。禁止用新样例覆盖既有库。
3. **逐例证据**。在 `tests/p0/test_gate.py` 复现只选择一条测试后其余样本缺行。在 `evals/p0/evidence.py` 与 `evals/gate.py` 登记新增样本并确保每个必测样本可追溯。不得因漏测改变分母。B0-04 只在临时仓运行负例。
4. **交付**。在 `README.md` 写明重跑与联调输入，在本目录的 `design.md`、`review.md` 记录各步设计、故障和回退。首审 `antigravity.md` 冻结。Antigravity 在固定提交上只读审查合成样例代码，仅可创建 `recheck.md`。Codex 负责实测和复核。禁止改动前端、锁文件、冻结契约、原迁移、范围规则或任何签核。

### 第一步　把授权决定放在锁等待之后

`/me` 与知识点读取共用成员查询。会话先按摘要取得行锁，用数据库当前时间校验有效期。查询用语句开始时间筛选可能有效的区间，锁定本租户、当前账号、目标课程班级的成员与班级行。获取全部行后再取一次数据库时间，同时校验会话和成员的左闭右开区间。这样即使撤权事务先拿锁、后提交，等待者也不会把开始查询的时间当作放行依据。若有新授权在等待期间才生效，下一次请求会按新状态读取。

外部不可见资源统一返回 404。内部只查询本租户，分别记录 NOT_CLASS_MEMBER、TARGET_NOT_IN_TENANT、MEMBERSHIP_PENDING 或 MEMBERSHIP_ENDED。知识点对象引用为 `course/` 加 UTF-8 编码的课程号、一个零字节和班级号的 SHA-256 前 24 个十六进制字符。成功时再附 `/r` 和权限修订号。切换账号只追加一条 SESSION_ROTATED 记录，用同样方法对原租户和账号生成 previous-actor 摘要。会话写入、轮换和审计共用一次提交，失败时不发送 Cookie。

### 第二步　分离演示与联调数据

`cb3cf1f` 已修复等待中的撤权，样例仍只有学员可以切班。保留默认 `p0-demo-1`，额外提供 `p0-joint-1`。导入命令将显式选择的样例传给原注册表，按相同的表清单、版本与行集合检查后再写入。只在独立空库中增加一个合成教师及两条成员区间。没有给原单班教师追加权限。样例与环境分开，`joint` 不改变应用配置或注册任何新路由。

### 第三步　每个必测编号保留一行

评测启动时按 B 组与样本编号创建固定行。pytest 实际选中的节点只绑定一次，未收集、被筛掉和未执行分别写明原因。重复或未知节点阻断本次建议，任何失败不得被后续成功覆盖。原 17 个样本全部保留，本次新增撤权等待、审计失败回滚、双班样例和证据完整性，共 21 个样本，仍属 B0-01 至 B0-04 四组。

### 停库验证引出的测试夹具返工

在 `2f42c2f` 上的第 22 次运行发现，`tests/p0/conftest.py` 的 temporary_db 把管理连接保持到整个用例结束。PostgreSQL 停止并重启后，原连接不能再清理本次临时库。这属于 B0-01 的测试故障。限在上述已许可文件内拆开创建和回收连接。创建时保留随机库的对象编号，清理时重新核对连接目标、库名与对象编号。若不匹配则保留现场。复测要让真实 PostgreSQL 在用例内停止、恢复，检查 HTTP、审计与临时库余量，最后复跑 P0。

### 独立审查后的补测范围

`2f42c2f` 为独立审查快照。受审实现、迁移、契约与评测逻辑固定。根据 [复验报告](recheck.md) 第三节，在 `tests/p0/test_database.py`、`tests/p0/test_sessions.py`、`tests/p0/test_gate.py` 补原样本内的断言。先查未生效成员对同班请求是否保持 404 且仅在内部标记 pending。再核对默认样例拒绝联调专用账号、四个操作的重复 Cookie 拒绝及审计、切换前账号摘要、配置保护、追加审计和评测异常。其余停库、等待超时及并发场景在隔离实例补充实测，不新增业务路由、样本编号或门禁项。
