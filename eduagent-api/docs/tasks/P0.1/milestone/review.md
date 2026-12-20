# P0.1 后端验收记录

## 本轮交接结论

2026-12-20，`dev/backend`。**后端离线实测 21/21，建议交付联调候选。正式 G0 仍受阻。** 代码与测试固定在 `91cee42181676faaef74e1c39a4ca1d24b75730d`，后续本轮仅更新文档。对比独立复验提交 `2f42c2f`，差异限于测试夹具、补充断言与任务文档。应用、评测器、依赖、迁移、契约没有再变化。原始 [设计与回档点](design.md)、[首审](antigravity.md)、[独立复验](recheck.md) 与下方历史结果分别保留。

| 后端检查 | 本次离线实测 | 可核验结果 |
| --- | --- | --- |
| B0-01 | 8/8 | 空库、重复升级与导入、拒绝未知库、约束、探针、重启、契约。默认样例 10 张表含迁移表，2 租户、12 账号、3 课程、4 班、12 个成员区间、8 个知识点、4 条依赖。重启用例保留 1 条已注销会话，0 条有效会话 |
| B0-02 | 4/4 | 本班 200。跨班、跨租户、已撤权、未生效均 404。双班测试使用独立的 p0-joint-1 样例，默认库不存在联调专用教师 |
| B0-03 | 7/7 | 等待撤权的请求 `fa7d8fb4f4204fe79b35f664b931c971` 返回 404。审计故障退出 `f241061eb91e42ffab064010c03c980e` 返回 503，0 次轮换与 0 次撤销 |
| B0-04 | 2/2 | 5 类范围负例各退出 2，失败必测退出 1，临时干净分支复核成功。漏测及重复登记均阻断。相对治理基线的 37 个路径全部位于已批准的后端清单内 |

复跑采用 [README](../../../../README.md) 的冻结命令与新目录。导出、范围预检、离线评测均退出 0。见 [31-acceptance 清单](../../../../artifacts/P0/31-acceptance/manifest.json)、[逐例](../../../../artifacts/P0/31-acceptance/cases.jsonl)、[汇总](../../../../artifacts/P0/31-acceptance/results.json) 和[路径](../../../../artifacts/P0/31-acceptance/scope.json)。额外的 [32-supplement](../../../../artifacts/P0/32-supplement/supplement.json) 使用随机库逐一验证未托管视图、序列及空迁移版本表，均拒绝接管。非法样例参数退出 2。会话在等待成员锁期间到期返回 401，内部 SESSION_EXPIRED。先发起注销再读身份得到 200/401。另在进程内注入一次异常验证 500 日志，响应及日志不含测试凭据或异常正文。补测不增加四组分母。

**判定与未测范围**。offline 为 REVIEW，失败 0、漏测 0、worker 0、后台任务 0。live 和 candidate 均为 NOT_RUN。原范围脚本从后端执行退出 2，原因是 Git 根在父目录。临时投影只得到 LOCAL_PRECHECK_ONLY。受保护 CI 的精确许可、正式契约发布清单、F0-01、J0-01 双浏览器配对和 G0 仍缺。没有签发联合记录或开启 P1。TestClient 的 httpx 弃用警告留待依赖变更时处理。首次版本无上一已验制品，禁止用保留撤权竞态的旧版本提供服务。

**归档说明**。以下按时间保存历史结果和返工过程，早期 13 项、17 项结果只适用于当时提交。原始运行产物保存在本机忽略目录 `artifacts/P0/`。归档后的复跑以对应目录中 manifest.json 的完整 be_sha 为准。联调包只含候选契约、合成样例与清单，未写客户端锁或独立签名。

## 判定边界

2026-12-20，`dev/backend`，本地演示，P0 首周。项目负责人通过会话确认了 37 个候选文件的上限、分步本地提交、隔离负例和合成数据审查。无历史业务版本可做兼容回放。原计划、检查器、前端、客户端锁和门禁均未修改。

| 项目 | 结果与限制 |
| --- | --- |
| offline | 首版固定候选 `58c0f5ff240f4a7386a1d186843593e6f833f9c9` 的 B0-01 至 B0-04 本地运行 13/13，建议人工复核。实际复测与后续结论见下文 |
| live、candidate | 均为 NOT_RUN。P0 不集成模型或替换候选 |
| 受保护范围检查 | BLOCKED。现有仓库根在后端上一级，原检查器从后端执行报 `run from repository root`。在临时仓用 Git 原始对象重建后端根并执行原脚本，结果仅为 LOCAL_PRECHECK_ONLY。未取得外部 CI 精确许可 |
| F0-01、J0-01、G0 | 未签发。未填写前端提交，未做双浏览器配对。必须用两端固定提交和同一契约验证同名课程、切班、撤权与审计，方可交由受保护流程签核。P1 未启动 |

## 复跑与计数

先按 [README](../../../../README.md) 设专用演示环境。依赖为 Python 3.12.16、uv 0.13.9、PostgreSQL 16.14、FastAPI 0.168.3 和 SQLAlchemy 2.0.59。使用本地真实 Compose 库和随机隔离库，测试数据为 p0-demo-1。测试中使用真实应用的进程内 HTTP 客户端，重启和数据库故障另走 Uvicorn TCP。无 HTTP 成功替身，无模型、向量、worker 或后台任务，任务数为 0。

| 检查 | 首版观测 |
| --- | --- |
| B0-01，6/6 | `uv sync --frozen --python 3.12`、`docker compose up -d --wait db`、`uv run --frozen alembic upgrade head`、`uv run --frozen python -m apps.api.seed --profile demo` 和复跑均退出 0。空库至 p0_1_foundation，二次迁移、导入后仍为 10 表，含 1 条迁移版本、2 租户、12 账号、3 课程、4 班、12 成员区间、8 知识点、4 依赖、初始 0 会话和 0 审计。三次 Uvicorn PID 30468、4128、24512。重启后可读，退出再重启后 401，保留 1 条已撤销会话 |
| B0-02，3/3 | 本班、跨班、跨租户、撤权重放分别 200/404/404/404。6 种授权组合与双租户同编号核对。错误来源及伪造字段等 10 次拒绝写 10 条审计、0 会话 |
| B0-03，3/3 | 修订从 1 到 2，学员撤权追踪号 `fc3feedeba704f8f9907ad01d11721e0` 对应 NO_ACTIVE_MEMBERSHIP_FOR_TARGET。教师随后读取追踪号 `70cdd2b245c542c39f4fbd9cf0367672` 对应 r2。四次异常 CSRF 令牌均未注销，正常退出和重放后共撤销一次 |
| B0-04，1/1 | 临时仓三个独立分支引入越界模块、错误迁移和失败必测，退出码 2、2、1。回到干净候选，未合并负例。首版整体路径预检 34 个文件。实际临时提交和断言见逐例包 |

首版 `uv run --frozen python -m evals.gate --stage P0 --profile offline --out artifacts/P0/03-first` 退出 0。原始证据保留在本机忽略目录 [03-first](../../../../artifacts/P0/03-first/)，含 manifest.json、cases.jsonl、results.json、review.md。受控环境须另存原始证据。未将日志、会话凭据或数据库连接写入版本库。

## 契约与故障复测

- 首次导出 `uv run --frozen python -m infra.local.export --write`，复导出省略写参数。四个操作的八个正反例和运行时描述比对通过。契约版本 `0.1.0-rc.1`，原始字节 SHA-256 `38a72d4b4f62b2ae7959fee4349f110620906aab498f25ee4e2b37d9cb88092a`。独立 `verification/verify_schema.py` 实测 SCHEMA_BYTES_OK，输入为本地冻结摘要，无独立发布签名。
- 01-red 首次收集因 apps 尚未实现退出 2。02-scope-red 复现 Windows CRLF 导致临时提交 diff 检查失败，改为 LF 后通过。04-rebuild 从子目录导出导致空归档，缺少 Alembic 配置，修正导出目录后 05-isolated 从 Git 根导出 HEAD:eduagent-api，独立离线安装并重启 Compose，13/13。
- 06-network 在 127.0.0.1:8000 建立 switch-a 会话并查询两班。停库后存活为 200，就绪、身份及退出为 503，退出追踪号 `f88c928fd59f4bcc9ffe24cf847724c5`。恢复后仍是 1 条有效会话和 4 条审计。再次退出后 0 条有效会话，重放 401，共 7 条审计。
- 07-omitted 只选 test_constraints，pytest 退出 0，评测器识别漏测 12 个样例，退出 1。复用运行号退出 2。08-concurrency 两个线程用独立连接并行导入两次后共 12 账号，同一会话并行退出得到 200、401，仅 1 次撤销和 1 条成功退出审计。

## 首审返工和复测

首轮 [Antigravity 静态审查](antigravity.md) 对应 `58c0f5f`，原树 `codex-agy/7bc1927435e1/bezeroaudit` 的报告与归档副本逐字节一致。历史会话现已无法查询，保留原报告的审查边界。

- [09-agy-red](../../../../artifacts/P0/09-agy-red/red.log) 留存 6 个失败。分别涉及异常迁移释放、环境覆盖、跨域与撤权理由、角色审计、重复 Cookie、错误输入的身份校验。[10-agy-retest](../../../../artifacts/P0/10-agy-retest/tests.log) 显示返工后 17/17。提交 `6a2f338` 同时增加旧迁移、检查器与跨项目路径负例。
- 本轮新建隔离 Compose 项目，因原端口已占用，仅用临时覆盖将本机端口改为 55508。原演示实例未操作。按 README 执行两轮升级和导入，依次返回 initialized、unchanged。契约复导出及独立字节检查均成功。[11-baseline](../../../../artifacts/P0/11-baseline/) 的 pytest 17/17。
- 从本地 Git 单独检出 `6a2f338f31cf416154d00b2da62e767d44ec1ab5`，仅展开后端目录，在新环境离线安装。首次范围预检提示 Clean checkout required。确认 Git 状态为空且未改任何候选文件后再跑，[范围结果](../../../../artifacts/P0/12-fixed/scope.json) 为 LOCAL_PRECHECK_ONLY 34。[12-fixed](../../../../artifacts/P0/12-fixed/records/) 离线评测退出 0，四组依次为 8/8、3/3、5/5、1/1。撤权请求 `35458c11bce44d3abad222cf4ef1b570` 记录 MEMBERSHIP_ENDED，教师请求 `4c12c199d40243139c6900ba2492279a` 记录 r2。负例退出码依次为 2、2、2、2、2、1。未签发门禁。

## 等待撤权的请求与审计故障

在 `8c73bdc` 上增加测试。运行 `uv run --frozen python -m pytest -q tests/p0/test_sessions.py -k "membership_recheck or audit_rollback" --tb=short`，首次退出 1。[13-lock-red](../../../../artifacts/P0/13-lock-red/red.log) 的 waiting-reader 实测为 1 条已撤销成员、200 和 OK。两个连接已进入锁等待，随后撤权提交。原查询沿用了开始等待时的时间，导致读到已撤权知识点。该候选不得放行或用于回退。审计写失败的回滚用例首次即通过。

修复后同一选择 2/2，`uv run --frozen python -m pytest -q tests/p0/test_sessions.py tests/p0/test_contract.py --tb=no` 为 12/12，均退出 0，见 [14-lock-retest](../../../../artifacts/P0/14-lock-retest/)。等待者分别得到空成员列表和 404，内部原因为 MEMBERSHIP_ENDED。隔离库拒绝两次审计插入时，切换和退出均为 503，无 Set-Cookie，原账号仍有 1 条有效会话、0 次切换及 0 次撤销。

## 双班样例交接

在 `cb3cf1f` 上运行 `uv run --frozen python -m pytest -q tests/p0/test_database.py -k paired_classes --tb=short`。[15-pair-red](../../../../artifacts/P0/15-pair-red/red.log) 因旧导入入口不接受 profile 退出 1。实现后复跑 1/1，`uv run --frozen python -m pytest -q tests/p0/test_database.py --tb=no` 为 7/7，均退出 0，见 [16-pair-retest](../../../../artifacts/P0/16-pair-retest/)。原 demo 导入仍为 unchanged。新的 joint 库两次导入后仍为 13 个账号、14 条成员区间。双向混用样例和撤权后重导均被拦截。

只读核对前端分支中的 P0.1 验收输入。前端联调用例需要双班教师，交接参数已写入 [README](../../../../README.md)。前端契约测试还假设成员可缺课程名和班名、知识点可缺 required，并读取知识点接口的 403 描述。当前候选要求上述字段，不可见资源使用 404。此处记录的是静态消费差异，待前端在自己的许可范围内用受控镜像复核。本轮不写客户端镜像或锁，不把后端两个测试会话当成 J0-01。

## 漏测负例与证据行

在 `dee7010` 设置 `PYTEST_ADDOPTS=-k test_constraints` 后运行 README 的 offline 评测命令。[17-selected-only](../../../../artifacts/P0/17-selected-only/) 只有 1/20，评测按预期退出 1，但 cases.jsonl 仅 1 行，unexecuted 为空。新增证据完整性测试后，[18-row-red](../../../../artifacts/P0/18-row-red/red.log) 复现 1 行与 21 个必测项不一致。修正后 `uv run --frozen python -m pytest -q tests/p0/test_gate.py --tb=short` 为 2/2，退出 0，见 [19-row-retest](../../../../artifacts/P0/19-row-retest/)。

## 申请独立复验的候选

代码提交为 `adc68b3342d46ae4822d3fc2c6d5a8e06e80edf6`。运行目录均在后端本地，逐例证据随候选交接，Git 中仅归档脱敏结论。基线到候选 36 个路径，原迁移、四个业务操作和八个正反例未改。应用导出字节匹配 `0.1.0-rc.1`。临时后端投影范围预检为 LOCAL_PRECHECK_ONLY。Git 总根的受保护检查仍缺外部许可。

- [20-selected-only](../../../../artifacts/P0/20-selected-only/) 重放相同漏测条件。pytest 退出 0，评测退出 1，21 行中 1 条实测、20 条 NOT_RUN，missing 与 unexecuted 都为 20，建议 BLOCKED。
- 移除选例条件，执行 `uv run --frozen python -m infra.local.export`、`uv run --frozen python -m infra.local.verify_scope --base $env:BASE_SHA` 和 `uv run --frozen python -m evals.gate --stage P0 --profile offline --out artifacts/P0/21-candidate`，均退出 0。见 [环境](../../../../artifacts/P0/21-candidate/manifest.json)、[范围](../../../../artifacts/P0/21-candidate/scope.json)、[逐例证据](../../../../artifacts/P0/21-candidate/cases.jsonl)和[汇总](../../../../artifacts/P0/21-candidate/results.json)。四组实测 8/8、4/4、7/7、2/2，无漏测、重复或断言失败，建议 REVIEW。TestClient 的 httpx 弃用警告 1 条，未变更锁。
- 撤销双班教师乙班权限后，追踪号 `59dfc8ae58fc437fb04b07f28c6071f5` 返回 404。等待撤权的知识点请求 `889483e4836d4d79bbf280090fc27dca` 记录 MEMBERSHIP_ENDED。失败退出请求 `191bbd6d629b4076ab713416d7cc4b5b` 返回 503，实际撤销 0 次。worker 及后台任务均为 0。
- 当前只申请复核 P0.1 后端的 offline 结果。live 与 candidate 均为 NOT_RUN，正式 F0-01、J0-01 和 G0 均为 BLOCKED。

## 停库恢复与测试清理

[22-http](../../../../artifacts/P0/22-http/http.json) 对应 `2f42c2fdfac59490f8c97ee77b37529e1676a193`。真实 Uvicorn 与 PostgreSQL 16.14 在本机运行。专用随机库升级后两次执行 `uv run --frozen python -m apps.api.seed --profile joint` 等效模块调用。两个 HTTP 客户端各自登录并切班，在库中结束教师乙班权限。对本轮专用容器执行 `docker stop` 与 `docker start`。故障期存活 200，就绪、身份、退出均 503，退出追踪号 `e00cf4f8dd7e4149bd2fd5731ccb8666`。恢复后 2 条有效会话，教师只剩甲班。并发退出 200/401，最后 0 条有效会话、17 条审计逐一对账，服务日志中未发现测试令牌。

本次整体退出 1。测试夹具使用停库前的连接回收随机库时出现 OperationalError 10053。核对本次独立实例、精确随机库名、对象编号 32206、样例版本与全部 17 个追踪号后，仅清理该次创建的库，确认遗留随机库为 0。保留原结果，重测另行编号。

[23-http-retest](../../../../artifacts/P0/23-http-retest/http.json) 记录的是 `98e23aa` 加尚未提交的测试夹具修正。相同停库流程退出 0，日志包含失败追踪号且无测试会话和 CSRF 值。拒绝追踪号 `26826704559c44a9979484c7d54a9bfa`，故障退出追踪号 `9e4fc472d11d48d39b8006370093603c`。恢复后原授权状态保持，全部 17 个业务追踪号与 17 行审计对齐，2 个账号各成功退出一次。正常回收后查询 pg_database 中 eduagent_test_ 前缀数据库余量为 0。

## Antigravity 独立复验与本地交叉检查

[复验原文](recheck.md) 的静态结论为受审后端源码无需返工。审查采用用户确认的本机配置 `Gemini Neon (XHigh)`，桥未返回实际模型或推理强度，不能据此确认数字 4。CLI 1.6.1，能力标识 `ce4ecf826e5d76156586`。静态预检 `62d1e0af4fa39bcfc1a19b01` 仅有 policy_unverified、no_preflight_commands 两项未知。预演通过后实际启动一次，未主动探测或跳过权限。

| 记录 | 核验内容 |
| --- | --- |
| 会话 / 作业 | `b3f38121afb4` / `1329d93873784f2c935d135fc3627654` |
| 工作树与分支 | `D:/BaiduNetdiskDownload/cc/.codex-agy-worktrees/b3f38121afb4/p0becheck`，`codex-agy/b3f38121afb4/p0becheck` |
| 受审提交 | `2f42c2fdfac59490f8c97ee77b37529e1676a193`，相对 `adc68b3` 仅增加 review.md 的候选记录 |
| 结果复核 | completed，退出 0，scope_status 与 diff_check 均为 passed，无 scope_violations。桥未单列 denied_actions。工具记录仅有文件读写，10 次读取错误均为猜测的文件名不存在，后续读取了正确文件。没有命令或权限拒绝事件 |
| 实际差异 | 状态、基线至 HEAD、暂存和未暂存 diff 以及 --check 均核对。仅一份未跟踪复验报告。已逐字节纳入主树，SHA-256 为 `78b3d8cb8621bbb5f66f240d354e657100444d7b37e37bd10e3bc38b924d94ea`。工作树保留，未合并分支 |
| Codex 复跑 | [28-agy-tree](../../../../artifacts/P0/28-agy-tree/) 在审查树用现有冻结环境运行导出与 pytest，21/21。因报告未跟踪，另仅检出该提交的后端，在全新环境运行 [29-reviewed](../../../../artifacts/P0/29-reviewed/records/)，离线评测 21/21，[本地范围](../../../../artifacts/P0/29-reviewed/scope.json) 36 个路径。无外部放行效力 |

受审快照以外，`eae5a37e4e17a4d1e6a4fd14138b77ccd76fc952` 只变更测试夹具及留档。[24-http-fixed](../../../../artifacts/P0/24-http-fixed/http.json) 重跑实际停库，退出 0，恢复后双注销为 200/401，两次有效退出对应两个账号，17 条审计无遗漏。[25-after-restart](../../../../artifacts/P0/25-after-restart/) 为 21/21。[26-concurrency](../../../../artifacts/P0/26-concurrency/concurrency.json) 的两次并行导入只有 12 个账号。两事务并发插入方向相反的依赖，READ COMMITTED 下一个提交、一个 23514，REPEATABLE READ 下一个提交、一个 40001，各保留一条边。[27-collect-only](../../../../artifacts/P0/27-collect-only/) 设置 `PYTEST_ADDOPTS=--collect-only`，21 个样本全部未运行，评测退出 1，再用同一目录退出 2。

## 独立意见补测

[30-edges](../../../../artifacts/P0/30-edges/target.log) 运行 `uv run --frozen python -m pytest -q tests/p0 -k "class_and_tenant_replay or paired_classes or audit_rollback or ambiguous_cookie or identity_audit or constraints or sandbox_configuration or incomplete_evidence" --tb=no`，8/8，退出 0。补测项纳入原样本。未生效区间对外返回 404，审计为 MEMBERSHIP_PENDING。默认库拒绝联调专用教师。单头及多头重复 Cookie 在 4 种操作上共 8 次拒绝，无 Set-Cookie，全部记录 AMBIGUOUS_SESSION。另核对轮换摘要、503 日志、PGSERVICEFILE、审计 DELETE、漏测、缺观测与清理失败。评测器事件测试使用构造的 pytest 生命周期事件，业务测试均使用真实数据库。
