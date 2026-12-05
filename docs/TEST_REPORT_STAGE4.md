# OneClick 阶段 4 验收

被测为 Windows 本机的 PySide6 应用与 Playwright Chromium。iPad 图为独立浏览器在触控视口下的真实渲染，未使用 iPad 真机。浏览器外部导航用隔离响应拦截，核对实际目标 URL 和窗口行为，未使用真实账号或访问私人对话。

## 工程验收

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| Windows 单元及便携文件 | PASS | 41 项。其中新增覆盖安全地址与拒绝恶意字段、重复 ID、同名不同 ID、未知版本、大小上限、失败时保留原设置和使用快照恢复。 |
| Windows 设置内导入导出 | PASS | 实际 Qt「跨设备」页、导出预览的勾选默认关闭、选择性导出文件、导入前备份。测试使用临时任务，以测试桩代替系统文件选择器。 |
| Windows 分屏及权限边界 | PASS | 冷启动、已重叠窗口复用、只补开缺失一窗、两窗最小化、任务切换、临时移动、自定义布局、共享标签安全分支全部通过。共享标签分支预期不强制重排。 |
| Windows 浏览器与 VS Code | PASS | Chromium 刷新和重启后复用。同站点三轮关闭恢复的实际滚动都为 680，任务卡一次点击、无需重新绑定。VS Code 1.149.0 实际恢复 `sample_b.py` 第 8 行第 12 列。编辑器前置有既有 Windows 限制。 |
| Windows 原有外观、悬浮 | PASS | 五主题、两密度、三种悬浮模式的功能样本，实际全屏时入口避让。Win+D 完整往返、其他显示器和 Explorer 重启保持待测。 |
| iPad PWA 宫格与本机数据 | PASS（浏览器） | 创建、编辑、删除、本机地址、主题持久、选择性导入、重复项保持、便携导出和本机备份恢复。预览在确认前不写入。样本链接更新后同一任务 ID 的直接入口到达新地址。 |
| 三类学习资源 | PASS（浏览器路由） | 逐次触发 LeetCode 题目、GitHub 文件的 `#L129` 和公开文档目标。另一步打开示例教学入口，保留场景资源页。路由测试使用隔离响应。示例公开页本身由检索分别核对。[LeetCode](https://leetcode.com/problems/climbing-stairs/) · [GitHub](https://github.com/python/cpython/blob/main/Lib/heapq.py#L129) · [Project Gutenberg](https://www.gutenberg.org/ebooks/1342) |
| 装机资源及离线 | PASS（浏览器） | 读取 standalone manifest 和图标，确认 Service Worker 控制页面，断网后重新打开首页及任务深链接并保留任务、主题和设备断点。外部站点缓存不在范围内。 |
| DesignDNA 实际渲染 | PASS（浏览器） | Rose 横 1194×834、竖 820×1180、窄窗 380×840，另测深色横屏。人工审图修正了三任务首屏的空栏、示例名称及首选资源单选框。 |
| iPad 平台字体、系统手势、节省的真实秒数 | NOT TESTED | Windows Chromium 的尺寸与渲染无法代替 iPadOS；本轮缺可操作的 iPad 和获准的 HTTPS 预览地址。 |
| 主屏目录 WidgetKit 扩展 | N/A | 本轮选 Apple 系统快捷指令作可行替代，原生扩展仍为后续目标。 |

## 三种真实入口分别验收

| 入口 | 已确认 | 日常路径目标 | iPad 真机实测 |
| --- | --- | --- | --- |
| 系统桌面小组件 | Apple 文档确认小号选一条指令，其他尺寸引用文件夹。浏览器确认同 ID 的深链接路由与更新后的直接打开。 | 选定按钮 1 点为目标。上下文不共享时改用公开资料的直接 URL 指令或 PWA 主屏入口。 | NOT TESTED。初装流程、确认次数、是否经过 Safari 或快捷指令、启动耗时均待测。 |
| Dock | Apple 文档确认从其他应用唤出 Dock 和切换应用。 | 固定图标成功时，手势 ＋ 点图标 ＋ 点任务。无需手动查找源链接。 | NOT TESTED。PWA 图标是否能固定及从 Safari、ChatGPT 调起独立 App 需验证。 |
| 完整主屏图标 | Apple 文档确认网页 App 安装。项目图标、manifest、宫格和离线外壳通过浏览器。 | 主屏点图标，再点任务。默认只自动打开首选目标，教学对话从同一任务再点一次。 | NOT TESTED。Safari 安装、真机登录、独立窗口和计时需验证。 |

自动排列 iPadOS 双窗口超出本阶段 PWA 能力。可以把两份资源逐个打开，再使用 Apple 的手动窗口并排；真实私人 ChatGPT 对话须在登录已有账号后用本人链接验证。完整测试按 [iPad 入口与真机验收](IPAD_STAGE4.md) 执行。

## 复跑

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -q
$env:ONECLICK_QA_OUT = "$PWD\.qa\stage4"
.venv\Scripts\python.exe -m tests.portable_ui_smoke
.venv\Scripts\python.exe -m tests.ipad_pwa_smoke
.venv\Scripts\python.exe -m tests.layout_stage35
```

浏览器测试使用项目预先配置的 Playwright 和 Chrome for Testing。可参照 [阶段 3.5 测试](TEST_REPORT_STAGE35.md) 的隔离环境。截图以明确标注的浏览器视口图交付，公开仓库同步源码与文本报告。
