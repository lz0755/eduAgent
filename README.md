# EduAgent V2.2｜双仓开发文档包

先打开 [接口契约与联调手册](00_EduAgent_V2.2_接口契约与联调手册.md)，再按下面的入口工作。每个目录可以单独发给相应开发者，目录内均含相同版本的 00 手册。

| 目录 | 第一本 | 主要内容 |
|---|---|---|
| `eduagent-web/` | [FE01 前端计划](eduagent-web/docs/FE01_Vue前端项目计划书.md) | Vue 3、TypeScript、路由与组件、模拟开发、契约消费、两种尺寸与浏览器验收 |
| `eduagent-api/` | [BE01 后端计划](eduagent-api/docs/BE01_后端项目计划书.md) | FastAPI、PostgreSQL、RAG、审批与任务、模型实验、数据与 API 验收 |
| `verification/` | [范围测试](verification/test_scopes.py) | 对两份范围检查器做临时 Git 仓库测试。另含 00 中的原始契约字节检查工具 |
| `examples/` | [联调记录模板](examples/joint.example.json) | 未签发的示例记录及两仓 P5.1 路径许可样例。全零提交号只是占位 |

## 怎样使用

1. 分别以两个项目目录作为各自独立工作区的起点，保留 `docs/`、`AGENTS.md` 和 `tools/check_scope.py`。已有仓库请先比较同名文件。不要把上层整个目录提交成一个业务仓库。
2. 每个项目按 01 计划选当周任务，查 02 架构，再将 03 第 4 节中的当前任务行与提示词交给编码工具。04 是验收人员的独立检查依据。先从 P0.1 开始。每一端单独通过后，还需按 00 的 J 用例在同一对真实制品上联调。
3. 规则与验收许可由独立流程保管，业务分支无法修改。相同周编号不代表可写另一端的文件。用独立分支进行旧阶段修复并复验。
4. 在整个压缩包解压后的根目录用 Python 3.10+ 和 Git 运行 `python verification/test_scopes.py`。仅在临时目录创建测试仓库，运行摘要与用例日志写入 verification 目录。该脚本不依赖安装 Vue 或后端服务。Windows 可使用 WSL。
5. `verification/verify_schema.py` 应在契约已发布后由 CI 从对应项目根目录调用，先由外部受控任务提供 `REPO`、`CONTRACT_VERSION`、`SCHEMA_SHA256`。它核验契约镜像配对和字节一致性。字段语义、业务路由和权限仍按验收书判断。

**当前交付内容**　9 份独立 Markdown 方案文档、两份仓库常驻指令、范围检查器、测试脚本与样例。共享手册在两仓各附一份完全相同的副本。未创建 Git 远程仓库、Vue 应用或 FastAPI 服务。工程启动和产品验收命令是开发任务的一部分，所有业务验收初始均为 NOT_RUN。
