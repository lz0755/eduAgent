# EduAgent 教学工作台

这里是 `eduagent-web/frontend`，当前只实现 P0.1 的本地前端候选。用 Node.js 24.18.0 和 npm 11.16.0，在本目录运行以下命令。

```bash
npm ci
npx playwright install chromium --only-shell
npm run dev:mock
```

打开 http://127.0.0.1:5173/ 。确认右上角显示“模拟模式”，选学员或教师，进入工作台。两张“数据库系统”课程卡分别对应甲班和乙班。进入课程后可在右上方切班。手机上从左上角打开导航退出。

## 运行检查

停止开发服务器后执行下列命令。浏览器测试独占 5173 端口，每次在全新上下文中启动对应模式并回收服务。

```bash
npm run test:unit
npm run test:contract:local
npm run build
npm run test:preview
npm run test:e2e:mock
```

- 本地接口检查只验证手册约束、消费假设和代理，明确过滤一条正式 OpenAPI 检查。构建执行严格类型检查、打包、模块和制品扫描、根页与静态资源 404 检查。
- `npm run test:preview` 在已构建的静态文件上做两种视口的前端故障注入，检查焦点、长追踪号、注销失败与路由加载失败。此命令不参与真实联调。
- `npm run test:contract` 还要求后端发布的 OpenAPI 3.1、配对锁和受保护环境提供的 `CONTRACT_VERSION`、`SCHEMA_SHA256`。本次没有发布包，缺件会以非零状态退出。
- `npm run dev:api` 只把同源 `/api` 请求代理到 `http://127.0.0.1:8000`。仅在开发环境提供手工输入演示账号的表单。正式静态包依赖外部已建立的同源会话。
- `npm run test:e2e:api` 需要独立 API 测试环境和已核对的契约。测试环境还需注入 `BE_SHA`、`P0_LEARNER`、`P0_TEACHER`、`P0_CLASS_A`、`P0_CLASS_B`、`P0_MARKER_A`、`P0_MARKER_B`。两个班级名和两个知识点标记来自受控合成样例。缺依赖时记录阻塞。成员撤销与审计仍须由联调方配合核验，禁止使用真实用户资料。
- 通过 `npm audit` 检查锁文件。对测试工具间接依赖的 glob 与 minimatch 做了显式版本约束，详情见 package.json。
- 正式站点先匹配 API，再处理静态资源，最后才允许页面回退到入口 HTML。代理不缓存私有响应、不自动重发写入。资源缺失返回 404。

[设计与回档](docs/tasks/P0.1/milestone/设计.md) · [验收与返工](docs/tasks/P0.1/milestone/验收.md)

每次浏览器运行在 `artifacts/P0/<run_id>/` 生成 manifest.json、cases.jsonl、results.json、review.md 和 ui 目录。仅模拟模式保留合成截图，不保存会话正文、凭据、浏览器登录态或原始追踪。运行输出不进入版本库。
