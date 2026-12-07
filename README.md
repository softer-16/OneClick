# OneClick｜个人学习场景工作台


## iPad 公开预览

[用 iPad Safari 打开 OneClick](https://softer-16.github.io/OneClick/) 即可体验三个公开示例。用 [阶段 4.2 配置步骤](docs/IPAD_STAGE42.md) 为任务设置系统快捷指令小组件，测试学习资料与私有 GPT 对话的分屏。公网仅提供示例，iPad 上的双开及并排需按设备验收。



## iPad 原型与跨设备

Windows 预览双击 [OneClick-iPad.cmd](OneClick-iPad.cmd)，使用 [三种示例场景](examples/portable.json)。真实 iPad 需要获准的 HTTPS 静态地址，随后从 Safari 安装主屏网页 App。系统小组件采用苹果快捷指令。Dock 固定、真实账号登录和多任务窗口需真机核实。[iPad 安装、Dock 与快捷指令](docs/IPAD_STAGE4.md)

从 Windows「设置 → 跨设备」选择导出或导入。在 iPad 工作台顶部导入，或在设置中导出便携文件或本机备份。两端会先预览，设备和私人对话配置默认留在本机。[字段说明](docs/PORTABLE_FORMAT.md) · [阶段 4 验收](docs/TEST_REPORT_STAGE4.md)


在 Windows 桌面上一键恢复学习场景。OneClick 可以把学习网页、ChatGPT 教学对话、VS Code 位置、本地文件、文件夹和应用组合到同一场景。

## 开始使用

1. 退出正在运行的旧版 OneClick，再双击 [OneClick.vbs](OneClick.vbs)。克隆源码后首次需要 Python 3.13 和 `.venv` 中的依赖，见下方开发环境。
2. 点悬浮入口，再点一行学习场景。场景面板立即收起。网页默认使用 Google Chrome 的现有正常配置，优先按资料在左、教学对话在右的 60:40 预设排列。
3. 用「添加学习场景」保存正在做的事情，或手动配置地址和路径。右键场景可编辑、重新分屏、调整比例、切换显示器和明确保存自定义布局。

在浏览器中混入其他标签、系统阻止前置或无法安全确认文件查看器时，OneClick 会提示需要手动切回或排放。应用会读取实际窗口边界来判断分屏结果。

## 扩展与自动续学

- 从「设置 → 扩展与连接」打开浏览器扩展管理页，加载 `extensions/browser`。已有 OneClick 扩展时，点其扩展卡上的「重新加载」，启用 0.3.6 的滚动恢复修复。已配对且保留扩展数据的情况下无需重新配对。
- 首次授权时，在 OneClick 扩展中粘贴一次配对码，并对需要自动续学的网站逐个选择「允许此网站自动续学」。任务中开启「自动保存学习进度」。
- 网页支持保存网址、标题及可获取的滚动位置。VS Code 支持恢复已关联工作区的实际文件和光标。可用 「安装 VS Code 断点扩展」或从交接包手动安装 VSIX。浏览器临时捕获与手动补录继续可用。
- `Ctrl+Alt+Space` 唤出面板，`Ctrl+Alt+K` 捕获当前学习场景，`Ctrl+Alt+S` 保存学习进度，可在设置里修改。

## 外观与本地数据

设置里可以选择「暖调纸感」「自然森系」「现代拼色」「深色玻璃」「玫瑰画册」，切换紧凑和舒适密度，设置「仅桌面显示」「始终悬浮」「贴边自动隐藏」及登录 Windows 自启。仅桌面模式根据 Windows 前台状态隐藏和恢复，快捷键随时可以唤出。个人推荐在设置中选择「玫瑰画册」与「舒适」。

任务、扩展配对信息和生成的工作区保存在 `%LOCALAPPDATA%\OneClick`。旧版的网页与源码断点可以继续读取。每个场景的布局由预设或显式保存的自定义位置决定。

## 开发和复跑

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

[设计规范](docs/DESIGN_SYSTEM.md) · [产品需求](docs/PRODUCT_REQUIREMENTS.md) · [架构](docs/ARCHITECTURE.md) · [Windows 3.6 实机测试](docs/TEST_REPORT_STAGE36.md) · [DesignDNA 收尾验收](docs/TEST_REPORT_DESIGNDNA.md) · [跨端最小方案](docs/CROSS_DEVICE_PLAN.md) · [阶段交接](docs/HANDOFF.md)
