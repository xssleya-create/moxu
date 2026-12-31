# 开发与测试

## 环境

- Python 3.13+
- Node.js 22+
- pnpm 10+
- Chrome（运行 Playwright UI 测试）

后端不依赖第三方 Python 包。前端依赖通过 `app/pnpm-lock.yaml` 锁定。

## 初始化

```bash
cd app
pnpm install --frozen-lockfile
pnpm build
python3.13 server.py
```

开发前端时可保持 `python3.13 server.py` 运行，修改 `app/src/` 后重新执行 `pnpm build`，刷新浏览器即可。

## 测试

### Python

```bash
cd app
python3.13 check.py all
```

报告默认写入 `app/test-results/python/`。测试使用独立临时目录，不会读写 `app/data/books.db`。

运行单个测试：

```bash
python3.13 check.py v2_xuanhuan
```

测试使用与生产相同的 SQLite schema、模型协议和 Job 状态机；在线请求由 mock 或本地样本替代，不会产生外部费用。

### UI

```bash
cd app
pnpm build
PYTHON=python3.13 pnpm test:ui
```

UI 测试启动临时服务实例，绑定随机临时数据目录和端口，并覆盖：

- 创建与设置；
- 模型档案与角色路由；
- Skill 与扩展页；
- 实时执行记录、暂停/恢复/重连；
- 图谱、状态账本、人物档案；
- 阅读器、排版设置、导出和删除确认；
- 移动端布局与无横向溢出。

输出默认写入 `app/test-results/ui/`。`PLAYWRIGHT_CHANNEL` 可覆盖浏览器 channel；若环境使用 Chromium，可设置为 `chromium` 并确保对应可执行文件可被 Playwright 找到。

## 数据与测试隔离

`test_app.Tests.setUp()` 为每个用例创建临时目录并调用 `server.init(temp)`。不要在测试中连接默认 `app/data/`，也不要把真实模型密钥写入 fixture。测试里的 `ui-secret-*`、`custom-key` 等均为假值。

UI 测试通过环境变量覆盖 `MOXU_DATA`、`PORT` 和离线演示延迟；测试结束会关闭临时 browser/server。

## 扩展开发

### 添加 Skill 或题材文风包

1. 在 `app/extensions.py` 添加带稳定 `id` 的定义；
2. 声明 `roles`、`license`、来源和可复用的提示规则；
3. 风格包填写 `style_pack`，并把段落画像仅当作诊断配置；
4. 为推荐、自动绑定和编辑器行为补充测试；
5. 不要写入真实小说原文、用户私稿或未授权语料。

### 添加 MCP

MCP 只能通过配置界面或安全配置 JSON 添加：

- 使用 HTTPS；
- 不提交 Token；
- 先健康检查，再审批工具；
- 任何新网络目标都要遵守 URL/SSRF 防护；
- 不执行服务提供的安装脚本。

### 数据库字段

数据库初始化在 `server.init()` 中执行，旧数据库用 `column()` 幂等补列。修改 schema 时：

1. 增加幂等迁移；
2. 为迁移后的读取路径写测试；
3. 不删除已有作品和版本表；
4. 在升级说明里提示用户先备份 `MOXU_DATA`。

## 提交前检查

```bash
cd app
python3.13 check.py all
pnpm test:ui
```

并确认：

- 没有真实 API Key、`.env`、数据库或 `test-results/`；
- 没有客户端小说原文、用户私稿和内部证据报告；
- 文档中的命令可以从干净 clone 执行；
- 变更没有破坏离线演示、失败恢复和导出流程。
