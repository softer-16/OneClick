# 开发进度


## 阶段 4.1 | GitHub Pages 和入口验证

- GitHub Actions 仅发布同版本 iPad 静态外壳与公开示例。HTTPS 首访、子路径、刷新、离线重开及线上版本迁移经过浏览器验收。证据和实际提交见 [部署报告](TEST_REPORT_STAGE41.md)。
- Apple 公开资料确认独立网页 App 和浏览器分别存储。公开预览含示例及入口诊断，真机阶段区分固定链接和现有数据容器中的动态任务链接。[iPad 逐步验收](IPAD_STAGE41.md)



## 阶段 4 | iPad 入口、便携任务与低摩擦启动

- 基线为公开 main `4d139e3`。交付 Windows 本机一键预览的 iPad PWA，带主屏图标、Rose/深色宫格、本地任务设置与离线外壳。Apple 系统快捷指令小组件与 Dock 路径记录在 [iPad 入口](IPAD_STAGE4.md)。
- 双端完成便携 v1 预览与确认，Windows 导入前备份，iPad 提供设备备份。深层链接按稳定 ID 解析，不携带私人地址。对浏览器路由、真实 Windows 分屏、断点及外观做回归。
- 41 项自动化测试和 Windows 核心回归通过。iPad 入口、Dock、真实账号和启动耗时仍待真机验收。项目保持本地运行，无本轮外部部署。[验收证据](TEST_REPORT_STAGE4.md)



## 2026-12-05 | 阶段 3.5 DesignDNA 收尾

- 核对 DesignDNA 的 `807f904a104c7708b42c9eb7b1d4cf826e6eedf4`，接入标准 Rose 配色，保留四个历史主题和本地用户选择。
- 更新任务图标、长文件名和行号显示、舒适布局的工具说明与独立新增区。五主题各两种密度在真实 Windows 界面渲染，Rose 舒适整屏图以项目输出交付。
- [DesignDNA 验收记录](TEST_REPORT_DESIGNDNA.md) 记录实际检查、原生点击回归和仍待用户验收的边界。
- [跨端最小方案](CROSS_DEVICE_PLAN.md) 是阶段 4 与 5 的候选开发顺序。本轮代码仍按本地模式运行。


## 2026-12-04 | 阶段 3.5 体验重构与分屏

- Windows 主面板改为纵向场景列表，提供真实断点、可选图标、单一添加入口与右键管理。四套主题、两种密度、入口大小与不透明度、三种显示模式沿用已有本地数据目录。
- 阶段 3 实机复现重叠后，改为布局和学习断点分别保存，旧自动布局不再读取为启动预设。安全复用的窗口与新窗口共用几何读回核验。
- 独立 Chrome 冷启、重叠重排、缺窗补开、两窗口最小化、任务切换、主动保存自定义布局和共享窗口安全分支已经实测。正常 Chrome 与真实 VS Code 的混合分屏通过。36 项自动化测试通过。
- 每站授权、网页滚动恢复、原生快捷键、v1 数据迁移以及 VS Code 实际活动文件和光标已回归。用户私人账号、桌面模式 Win+D 完整往返、多屏混合 DPI 与 Explorer 重启留作实机复核。
- 核心文件为 `oneclick/layout.py`、`launch.py`、`windows.py`、`ui.py`、`themes.py`、`layout_ui.py`、浏览器扩展及测试。项目源码与适合公开的文档按用户授权同步至 [GitHub](https://github.com/softer-16/OneClick)。实机图和本地验收证据通过阶段交接 ZIP 传递。
- [设计规范](DESIGN_SYSTEM.md) · [分屏实机、复现与性能](TEST_REPORT_STAGE35.md) · [阶段交接](HANDOFF.md)

## 2026-12-03 | 阶段 3 日常体验、可靠性和主题

- 基于原项目交付每站可撤销授权、Chrome 自动续学和窗口复用、捕获快捷键、一次性扩展引导，以及雾紫、石墨、暖纸三套主题。
- 基线从已验收的阶段 2 ZIP 逐文件比对后建立，基线提交为 `d8bf8a4`。浏览器新增 `handoff.js` 和本机关联生命周期。桌面新增 `browser_sessions.py`、`hotkeys.py`、`settings_ui.py`、`themes.py`。
- 回归修复了中转页同址跳转偶发不稳定的问题，改为不同且明确的本机交接路径。已确认窗口遇到系统前置拒绝时维持原窗口；深色模式的任务列表背景也已按截图反馈修正。
- 32 项自动化测试通过。真实 Chrome 的三轮一键续学、工作线程与本机服务重启、VS Code 切换后的实际 8:12、同屏 150% DPI 和全局快捷键有隔离实测记录。
- VS Code 0.3.0 本机安装完成，Chrome 解压扩展加载与每站确认留给用户。当前无远端推送。实际账号、混合 DPI、系统桌面专属显示及开机后的启动行为待后续。[阶段 3 测试报告](TEST_REPORT_STAGE3.md)

## 2026-12-03 | 阶段 2 通用场景与动态续学

- 交付通用资源编辑、自动捕获、手动与自动断点、任务续接、窗口复用与布局保存、Chrome 偏好、用户自启开关。保留阶段 1 项目路径、协作规则和已交付压缩包。
- 扩展目录新增 Chrome／Edge Manifest V3 与 VS Code 插件。主要修改 `storage.py`、`launch.py`、`windows.py`、`ui.py`、`main.py`，增加 `bridge.py`、`progress.py`、`scene_ui.py` 和 `autostart.py`。测试和阶段交接文档已同步。
- 初版验收后收紧可捕获窗口到当前屏幕，初始网址或源码项目改变时让旧绑定失效。补齐 Chrome for Testing 的真实活动标签和窗口变更证据，以及 VSIX 安装和异常分支测试。
- Windows 双场景与 Chrome／Edge 网页续接、VS Code A 到 B 实际光标恢复均通过。通用 PDF 任务完成系统打开请求级验收。真实用户账号、正常登录启动与多屏拓扑仍待进一步体验。详见 [测试报告](TEST_REPORT_STAGE2.md)。

## 2026-12-02 | 阶段 1 Windows 原型

- 按已批准范围交付悬浮入口、任务配置界面、LeetCode 与本地源码两类启动、60% / 40% 尝试布局和逐项状态反馈。
- 新增 `main.py`、`OneClick.vbs`、`oneclick/`、`requirements.txt`、`.gitignore`、`examples/` 和 `tests/`。创建项目独立 `.venv`，安装 PySide6 Essentials 6.12.1 和 Shiboken6 6.12.1。更新 README、架构、决策、进度和交接文档。
- 初版验证后修正示例 ID、URL 控制字符校验、Qt 屏幕和锁 API、工具窗退出时的事件循环、Windows 用户浏览器关联、临时页面标记和实机测试等待方式。
- 15 项自动化测试通过。两类真实桌面演示各确认并排布 2/2 个窗口，三个专用页面收到请求。冷进程首次渲染约 2.03 秒，启动任务约 1.68 秒和 4.39 秒。详细口径、资源数据和实机缺口见 [测试报告](TEST_REPORT_STAGE1.md)。
- 后续待核实际账户会话、多配置文件、多屏混合 DPI、真实工作区与未保存文档的交互。当前无远端发布和云服务。

## 2026-12-02 | 阶段 0 项目初始化

### 已完成

- 创建稳定项目目录 `%USERPROFILE%\Documents\Codex\OneClick`；检查时目标目录尚不存在。
- 运行 `git init --initial-branch=main`，Git 返回项目自身的仓库根目录和 `main`。本轮初始化采用未提交的本地仓库，等待后续基线管理。
- 创建七份 Markdown 文档。内容涵盖定位、协作规则、产品需求、技术可行性、进度、决策与交接。
- 用官方资料调查 Windows 布局、浏览器与编辑器集成、iPad 入口和同步约束。当前没有产品源代码、安装的项目依赖、云服务或远端 Git 配置。

### 本机实测

- Windows 11 25H2 x64，内部版本 `10.0.26200.9974`，PowerShell 7.6.9。证据来自 Windows 注册表、进程环境及 Python 平台返回。Python 可解析 `User32.SetWindowPos` 符号，尚未移动任何窗口。
- Python 3.13.12，`py` 可定位该解释器，pip 25.3。内置 `sqlite3` 对应 SQLite 3.50.4，Tk 8.6 可导入，当前解释器未找到 PySide6。
- Node.js 24.17.0（win32 x64），npm 11.13.0（通过 `npm.cmd`），Git 2.53.0.windows.2。
- VS Code 1.148.0 x64，`Code.exe` 文件产品版本、安装包元数据与 CLI 输出一致。`code --version` 同时报进入安装目录的 `EPERM`，即使包装命令最后返回 0，也须实测应用启动、参数传递及窗口行为。
- `dotnet --list-sdks` 无 SDK 条目，`dotnet --list-runtimes` 发现 .NET 8.0.21 基础运行时。`winget` 可定位入口但当前进程无法执行，版本未知。CIM 查询未获访问，改用本机注册表确认系统版本。

### 验收记录

- 阶段 0 基线检查通过。已在指定目录从 Git 验证仓库根目录、`main`、七份未跟踪文档、空远端与引用列表，以及 `git fsck --full`。同名会话挂载目录与项目仓库是两处独立路径，本项目以后以 `%USERPROFILE%\Documents\Codex\OneClick` 为准。
- 七份文档通过严格 UTF-8 解码、标题检查和 11 处相对链接检查。交接文件检查限于本轮七份文档，未发现凭据格式、实际 ChatGPT 会话地址或邮箱。验收后更新了 `ARCHITECTURE.md` 的苹果官方引用与 Supabase 说明，并补齐本文件和 `HANDOFF.md` 的验收记录。
- 当前无应用可运行。悬浮交互、真实网页会话、布局、开机自启、iPad 和同步均未做端到端测试。

### 下一阶段提案

由产品方确认首个演示任务、浏览器及桌面模式语义后，在 Windows 上验证手动配置任务 → 同时打开题目与对话 → 尝试安全排布。补测 VS Code 路径与行列定位。待决策见 [决策记录](DECISIONS.md)。
