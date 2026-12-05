# OneClick｜阶段 3.5 交接


## 阶段 4.1 · iPad 公开预览

[OneClick 公开预览](https://softer-16.github.io/OneClick/) 已通过 GitHub Pages Actions 发布。任务和题目选择仅限公开示例。Safari 首访再到安装、Dock、小组件与动态续接，按 [步骤 A–H](IPAD_STAGE41.md) 完成。A 已可开始，真机记录仍待用户。两个浏览器上下文的存储差异、缓存及 HTTPS 测试见 [阶段 4.1 验收](TEST_REPORT_STAGE41.md)。



## 阶段 4 · iPad 原型与系统入口

交付可从 Windows 双击的 [OneClick-iPad.cmd](../OneClick-iPad.cmd)、任务 ID 直接链接、独立设备启动配置，以及 [便携场景文件](PORTABLE_FORMAT.md)。Windows 的「跨设备」页提供预览、逐项确认与导入前备份。iPad 原型在浏览器跑通三种启动目标、更新后沿用旧入口、离线、导入及恢复。Windows 核心回归通过。

[阶段 4 验收记录](TEST_REPORT_STAGE4.md) 区分浏览器验证、Apple 文档与真实设备验证。下一步拿到批准的 HTTPS 预览地址后，从真实 iPad 分别核对快捷指令小组件、Dock 和主屏网页 App。私人会话由本人填写，Windows Win+D 往返、多屏混合 DPI 和 Explorer 重启延续待测状态。

[系统入口与原生升级路线](IPAD_STAGE4.md) · [阶段 5 同步边界](CROSS_DEVICE_PLAN.md)



## 2026-12-05 · DesignDNA 收尾增量

原双击入口可直接使用。在「设置」选择「玫瑰画册」和「舒适」可体验个人推荐搭配，确认后才写入当前设备。场景断点、浏览器绑定及窗口模式沿用旧数据。新增场景仍通过独立底部工具区。

- [DesignDNA 来源与界面规则](DESIGN_SYSTEM.md) · [五主题实机结果与功能回归](TEST_REPORT_DESIGNDNA.md)
- 交付图为 Rose 舒适布局的真实整屏图，使用隔离示例与专用桌面背景，截图只通过阶段交付提供。
- 真实私人账号、Win+D 往返、多显示器混合 DPI 和 Explorer 重启仍需最终用户侧验收。
- [跨端最小方案](CROSS_DEVICE_PLAN.md) 供阶段 4、5 决策。保留本地 JSON 和设备独立配置，阶段 4 优先离线可携带方案，阶段 5 再评估受控账号同步。


2026-12-04 · 面向独立 ChatGPT 产品设计与验收项目。

## 开发交付与用户验收

已交付 Windows 主面板、四套主题、两种密度和三种悬浮入口。已复现并修复阶段 3 同一任务复用后不重新排布的问题。双 Chrome 和 Chrome + VS Code 的主屏 60:40 分屏实测通过。真实私人任务与主界面观感仍待用户验收。

本机先退出旧版再双击 [OneClick.vbs](../OneClick.vbs)。Chrome 已经加载本项目扩展的用户需要在扩展管理页选择「重新加载」以读取 0.3.5 的窗口信息。已保留扩展数据的情况下无需重新配对。VS Code 扩展和任务数据沿用现有版本。具体步骤见 [README](../README.md)。

## 如何复核

- 先读 [分屏专项与实机报告](TEST_REPORT_STAGE35.md)，再看交接 ZIP 的 `evidence`。有原阶段重叠基线、实际边界 JSON、四套完整桌面图、两种密度、已知错误处理及网页与编辑器断点证据。
- 验证重复点击同一真实 Chrome 场景。先将资料和教学窗移到左侧重叠，再从悬浮入口点场景。预期两个独立且已授权的浏览器窗口复用并回到左右区域。右键场景可设置比例、交换和指定主要窗口。
- 验证舒适与紧凑、常驻与贴边。仅桌面模式使用 Windows 前台桌面判定，真实 Win+D 往返及 Explorer 重启仍待用户侧验证。对正在使用的工作环境无需重启 Explorer 做测试。
- 多屏、混合 DPI、任务栏换边和分辨率热切换仍待物理设备测试。普通文件使用 Windows 关联打开，查看器窗口只有能验证归属才可移动。共享浏览器窗口在运行日志中有独立安全降级证据。

## 后续产品判断

先由用户试用一个已有网页场景与一个已有源码场景，确认四套主题中的日常默认方案、显示模式以及已授权 Chrome 复用时的实际操作负担。iPad 宫格方向见 [设计规范](DESIGN_SYSTEM.md)。本轮 Windows 体验结论先于后续平台开发。

## 发布与隐私

经用户确认，已验收的项目源码与可公开文档同步 [GitHub 公开仓库](https://github.com/softer-16/OneClick)。后续阶段沿用 [AGENTS.md](../AGENTS.md) 的同步与隐私规则。私人配置、账户、真实会话、虚拟环境和未经检查的桌面记录留在本机。
