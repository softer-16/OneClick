# OneClick 阶段 4.2 测试报告

## 核心验收

- **A｜系统小组件直接点任务。待 iPad。** 苹果文档支持由文件夹提供多条指令，项目提供两层快捷指令动作模板和每场景固定名称的 JSON。浏览器检查确认新题目和对话使用同一文件名，公开示例配置不写入私人值。真实小组件显示、文件权限、首次提示与一次点按尚未实测。当前模板是可复用动作说明，尚无苹果签名的安装文件。
- **B｜资料和原 GPT 对话自动并排。待 iPad。** 本机模拟成功从同一场景解析资料和测试用 GPT 深层地址，并验证资源各自打开独立浏览上下文。外部响应全部由测试截获。系统窗口坐标、URL 指定 App、登录态与对应的真实对话均待真机。公开示例缺省教学对话，避免把 ChatGPT 首页误计为成功。
- **C｜重新进入 OneClick 立即切换。Chromium 通过，待 iPad。** 旧 `open=primary`、任务详情外链、模拟前台恢复和历史缓存恢复使用工作台地址，场景列表与已保存进度可复用。实机 Safari、独立网页 App、主屏与 Dock 对唤回的表现仍未实测。保留全量数据，测试覆盖备份恢复。

## 实际运行

- `tests.ipad_pwa_smoke` 通过。覆盖旧入口、第三方链接独立打开、模拟后台恢复、回到列表再打开不同场景、同名快捷指令配置、便携导出剔除私人对话、本机备份恢复及离线重开。
- `tests.ipad_pages_smoke` 本机构建通过。覆盖 `/OneClick/` 子路径、独立存储容器、旧路由回退、公开配置 JSON、离线与更新迁移。激活新版本后旧示例状态及其他项目缓存保留。
- Windows 41 项 unittest 全部通过。使用工作区内临时目录和 Qt offscreen，实际外部应用窗口未在本轮重测。
- 检查了 Chromium 渲染的 Rose 舒适横屏与窄窗，另运行竖屏和深色截图验证。现有布局和样式表继续沿用。DesignDNA 的上游 main 复核仍为 [807f904](https://github.com/softer-16/DesignDNA/tree/807f904a104c7708b42c9eb7b1d4cf826e6eedf4/personal-design)，本轮读用户级技能及界面相关参考。
- 补验修正了新导出改变测试数据后，后续用例仍以旧断点作为预期的问题。浏览器下载改用工作区目录，避免受限临时目录导致的取消。公开预览中原 ChatGPT 首页占位已移除。
- Pages [部署运行 47628136940](https://github.com/softer-16/OneClick/actions/runs/47628136940) 成功，线上外壳为 `5746b26`。用独立 Chromium 配置在公网 HTTPS 重跑，通过了 manifest 与图标、隔离容器回退、同一详情链接读取更新后的题目、公开 JSON 导出及已缓存站点离线重开。外部学习目标由测试截获，真机验收状态不变。

## 复跑

从项目根目录使用已有 Playwright 与 Chromium。以下命令中的 QA 依赖是 Windows 本机已有目录。

```powershell
$env:PYTHONPATH = (Resolve-Path '.qa/pw').Path
$env:PLAYWRIGHT_BROWSERS_PATH = (Resolve-Path '.qa/browsers').Path
$env:ONECLICK_QA_OUT = Join-Path (Get-Location) '.qa/stage42-pwa'
.venv\Scripts\python.exe -m tests.ipad_pwa_smoke
.venv\Scripts\python.exe -m tests.ipad_pages_smoke
$env:QT_QPA_PLATFORM = 'offscreen'
$env:TEMP = (New-Item -ItemType Directory -Path '.qa/stage42-temp' -Force).FullName
$env:TMP = $env:TEMP
.venv\Scripts\python.exe -m unittest tests.test_oneclick tests.test_stage2 tests.test_stage3 tests.test_layout_stage35 tests.test_portable_stage4
```

真机证据和动作顺序见 [阶段 4.2 引导](IPAD_STAGE42.md)。用测试链接判定窗口与路径，汇报真实私人场景时只记录成功与否和必要的系统版本。
