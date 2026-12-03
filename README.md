# OneClick｜个人学习场景工作台

OneClick 把网页、教学对话、本地文件、文件夹、VS Code 和应用组合成可继续的学习任务。Windows 入口支持拖动、吸附、保持置顶和开机自启。

## 启动和使用

1. 如果阶段 1 仍在运行，从原面板点击「退出」。然后双击 [OneClick.vbs](OneClick.vbs)，当前电脑已有项目虚拟环境。
2. 点击悬浮图标，选择任务卡片或「继续上次」。在「新建任务」中按需添加和排序资源。
3. 网页优先使用 Google Chrome，沿用其正常配置。可在「设置 → 网页打开方式」改为跟随 Windows 默认浏览器。
4. 「捕获当前场景」可复核扩展提供的网页和编辑器快照，也可从同屏可见窗口选择应用。无法获取内部状态时可以手动补充。
5. 在任务的「…」菜单选择「保存当前进度」。扩展连接并绑定后会读取实时状态。没有扩展时可选「补录断点」，原始地址和路径仍会保留。
6. 在任务编辑中开启「跟踪」，已绑定的网页和工作区才会后台更新。程序退出或切换任务时尽可能保存已经收到的状态。

## 启用扩展

- **Chrome** 打开 `chrome://extensions`，启用开发者模式，选择「加载已解压的扩展程序」，选 [extensions/browser](extensions/browser/manifest.json) 所在目录。点击浏览器工具栏的 OneClick，从桌面「设置」复制配对码并连接。打开要记录的标签页，在扩展中选择任务资源，点击「绑定并保存此标签」。Edge 可在 `edge://extensions` 使用相同步骤。
- **VS Code** 在扩展视图右上角菜单选「从 VSIX 安装」，选择交接包内的 `oneclick-breakpoints-0.2.0.vsix`。从 OneClick 启动的任务工作区会使用任务身份。已有工作区可从命令面板运行「OneClick: 绑定当前工作区」。随时可以运行「OneClick: 保存当前源码断点」。
- **从已打开的内容建任务** 可在浏览器扩展点「捕获当前页」，或在 VS Code 命令面板运行「OneClick: 捕获当前编辑器」。然后到 OneClick 点「捕获当前场景」刷新、勾选并确认。

网页跨来源时浏览器会撤销临时权限，需要在新来源主动绑定。关闭或重开标签后，已保存断点仍可恢复，新标签需要再次绑定才继续自动跟踪。同网址可以在扩展内按需恢复已存滚动位置。

## 本机数据和恢复

任务、配对信息和生成的任务工作区位于 `%LOCALAPPDATA%\OneClick`。首次打开 v1 配置时会先保留 `settings.v1.backup.json`。配置损坏时应用会提示，原文件保留。恢复备份前先退出 OneClick，并保留当前文件副本。开机自启默认关闭，开关只操作当前 Windows 用户的 OneClick 启动项。

## 开发与复跑

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

- [协作规则](AGENTS.md)
- [产品需求](docs/PRODUCT_REQUIREMENTS.md)
- [技术架构](docs/ARCHITECTURE.md)
- [开发进度](docs/PROGRESS.md)
- [决策记录](docs/DECISIONS.md)
- [阶段交接](docs/HANDOFF.md)
- [阶段 2 测试报告](docs/TEST_REPORT_STAGE2.md)
