# DesignDNA 收尾验收 · 2026-12-05

实机环境为单台 Windows 显示器，物理分辨率 2560×1600，Qt 缩放比例 150%。视觉、Chromium 和 VS Code 使用隔离场景与临时配置。截图中使用专用中性桌面背景和示例任务，遮盖可能出现的无关通知与任务栏。

## DesignDNA 交付清单

| 检查项 | 状态 | 证据或边界 |
| --- | --- | --- |
| 任务、受众、格式与明确要求 | PASS | Windows 纵向工作台与原启动入口，Rose 可选，已有偏好继续读取。 |
| 内容、数据、素材与来源 | PASS | 示例名称明确用于验收，文件名及断点由示例数据读出。Rose 排色对应 [DesignDNA 固定提交](https://github.com/softer-16/DesignDNA/tree/807f904a104c7708b42c9eb7b1d4cf826e6eedf4/personal-design)。图标在 Qt 内绘制。 |
| 颜色语义和对比度 | PASS | 图标采用不同轮廓区分功能。按 WCAG 相对亮度公式测试主要文字、提示、图标与常见背景组合，五套最低值依次为暖调 5.10、森系 5.11、拼色 5.37、深色 5.97、Rose 5.83。 |
| 标题、真实断点、辅助说明和主动作 | PASS | 350 逻辑像素的面板，紧凑 52、舒适 70 逻辑像素行高。长文件名中间省略且末尾行号可见，悬停可看完整文字。 |
| 中文字体 | PASS | 10 种显示组合均通过 Qt 读回 Microsoft YaHei UI，中文渲染目视检查。 |
| 跨系统字体回退 | NOT TESTED | 当前仅验证安装微软雅黑的 Windows 主机。 |
| 卡片、装饰与标签 | PASS | 任务采用行分隔，语义图标区分网页、代码与资料；新增为独立工具区。 |
| 软件任务、配置、焦点、状态与模式 | PASS | Tab 从第一任务进入第二任务，主题状态和字号在实机渲染核对。始终悬浮、贴边传感、普通应用前台时仅桌面入口隐藏及实际全屏避让均有证据。 |
| 科研、PPT、个人站及海报规则 | N/A | 本轮交付物为本地 Windows 软件。 |
| 实际渲染与修正 | PASS | 五主题 × 两密度全部渲染并审图。看图后优先展示源码文件名和行号，完整桌面 Rose 图另行本地交付。 |
| 可编辑源、预览、变更与限制 | PASS | 本仓库代码、实际截图、验收记录、交接与跨端规划。 |
| 最终用户观感、屏幕阅读器与额外设备 | NOT TESTED | 待本人真实账号和偏好确认。Win+D 完整往返、物理多屏混合 DPI 和 Explorer 重启也未重复验证。 |

## 功能回归

- **PASS** `unittest` 执行 36 项。主题持久化另验证旧「自然森系＋紧凑」成功读回，主动保存「Rose＋舒适」也成功读回。
- **PASS** 隔离 Chromium 完成真实 Windows 分屏。双窗冷启动、重叠修复、只补开一窗、两窗最小化、场景往返、临时移动恢复布局及自定义布局均达到实际边界与可见性检查。共享标签窗口未强制重排。第一轮原生测试出现点击遮挡和过期按钮句柄，后续在专用测试面板前移并验证点击命中后重跑通过。产品分屏代码沿用阶段 3.5。
- **PASS** 同站多任务、服务及扩展重启、三轮关闭后恢复均通过，恢复页 `/b` 的滚动位置为 680。真实账号及其无关标签不在验收数据中。
- **PASS** 隔离 VS Code 1.149.0 从文件 A 切换并恢复到 `sample_b.py` 第 8 行第 12 列，经实际编辑器状态核对。切换时遇到一次 Windows 前台限制，恢复内容仍正确。
- **PASS** 三种悬浮模式和全屏避让。最小窗口宽度不能满足预设时，分屏报告尺寸及重叠问题。实机资料限于当前 Windows 主机。

## 复跑

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -q
$env:ONECLICK_QA_OUT = "$PWD\.qa\design-check"
.venv\Scripts\python.exe -m tests.design_dna_smoke
.venv\Scripts\python.exe -m tests.ui_stage35
```

如已准备阶段 3.5 的 Playwright 与 Chrome for Testing 环境，可按 [阶段 3.5 验收报告](TEST_REPORT_STAGE35.md) 设置对应路径，再运行 `tests.layout_stage35`、`tests.browser_stage3` 与 `tests.vscode_smoke --switch-check`。桌面截图保存于测试目录，外发前须单独复核。
