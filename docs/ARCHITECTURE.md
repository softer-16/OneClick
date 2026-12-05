# 技术架构与可行性

## 阶段 3 已实现

- **浏览器关联。** 已配对的扩展只能凭本次 OneClick 启动产生的回环标记与一次性凭证领取资源。每次领取以新的随机凭据取代同一任务资源的旧凭据。最新凭据在本机持久化，绑定在浏览器会话中保留，以支持工作线程和本机服务重启。网址或浏览器窗口标题本身不能建立关联。
- **权限。** Manifest V3 把普通网站列为可选权限，首次经用户操作申请一个协议和主机。扩展额外检查完整来源（含端口）、标签页、原窗口和资源凭据。手动模式保留 `activeTab`。离开来源后原自动绑定失效。浏览器和桌面都过滤可识别的认证路径和临时凭据参数。扩展只读取网址、标题、滚动位置等所需元数据。[Chrome 可选权限](https://developer.chrome.com/docs/extensions/reference/api/permissions) · [activeTab](https://developer.chrome.com/docs/extensions/develop/concepts/activeTab)
- **窗口与断点。** 任务资源 ID 独立于阅读位置。浏览器经扩展确认的原标签页参与前置；已有原编辑器窗口经 Win32 归属校验后可恢复。复用保持当前窗口几何。前置受限时提示从任务栏切回。无可信证明不移动外部窗口。[Win32 前台窗口限制](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setforegroundwindow)
- **捕获与维护。** 桌面捕获用短时票据通知绑定网页和编辑器。普通窗口只从同屏列出标题，用户选中后才尝试取可执行路径。并行扩展更新由桌面单一队列合并为本地写入，迟到事件再检查资源和凭据，失败保留待写数据并退避重试。
- **Windows 体验。** 组合键通过 Win32 注册并处理冲突。PySide6 保留共用界面结构，三套颜色配置使用同一主题系统。可选全屏避让仅检测同屏前景窗口；系统桌面专属显示留待后续。[Win32 RegisterHotKey](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-registerhotkey)

## 阶段 2 已实现

- **数据。** `storage.py` 管理 v2 场景、资源 ID、Windows 配置、最近使用和独立断点。v1 迁移先保存原始字节，再原子替换，迁移失败可恢复。缺失的源码最新文件回退到原始任务文件。
- **本机捕获。** `bridge.py` 只绑定回环地址，按本机配对凭据、请求来源、资源类型与模式校验，拒绝超长与未授权请求。它只提供控制查询和捕获事件入口。`progress.py` 负责读取队列、防抖和更新现有任务，手动获取使用独立票据等待新回执。
- **扩展。** 浏览器 Manifest V3 使用 `activeTab`、脚本注入及本地存储，绑定仅限用户选的标签页和当前来源。VS Code 扩展使用工作区和活动编辑器 API，读取文件、光标和可见范围。真实应用均不读取浏览器凭据或未保存源码正文。[Chrome activeTab](https://developer.chrome.com/docs/extensions/develop/concepts/activeTab) · [VS Code API](https://code.visualstudio.com/api/references/vscode-api)
- **窗口。** Chrome 为 OneClick 首选浏览器，不指定新用户配置。任务窗经新句柄、可执行路径及专用标记确认后才尝试布局。运行期使用窗口属性验证归属，窗口退出即失效。相同目标的已知窗口可以沿用，布局存储使用工作区相对坐标。中转临时页保留目标网址的直接入口。
- **边界。** 普通文件与应用由 Windows 打开。没有独立可验证的新窗口时，不对其做布局。浏览器新标签需主动绑定；同网址的滚动可从扩展应用。任务自启只写当前用户专用 Run 值。

## 阶段 1 已实现

- `main.py` 与 `OneClick.vbs` 提供普通用户桌面入口。PySide6 Essentials 6.12.1 支持当前 Python 3.13.12。`QLockFile` 按本地数据目录实现单实例。
- `oneclick/ui.py` 管理悬浮控件、配置表单和后台工作线程。`oneclick/storage.py` 用版本化 JSON 和稳定任务 ID 记录配置。写入通过同目录临时文件替换。文件缺失在保存和重新启动任务时分别检查。
- `oneclick/launch.py` 提交资源启动，通过 `oneclick/windows.py` 在启动前后核对顶层窗口。浏览器优先使用当前用户的 HTTPS 关联。对 Edge、Chrome、Brave 使用 `--new-window` 加短时本机标记页。标记仅在回环地址和当前任务有效，识别后将浏览器跳转到最终网址。VS Code 启动使用本机生成的每任务工作区和 `--goto`。
- 布局以悬浮图标所在屏幕工作区的物理像素计算，默认 60% / 40%。窗口须为本次新出现、归属匹配且唯一，再尝试排布。随后回读窗口几何。现有工作区复用、应用权限、未识别标题和应用最小尺寸可能使布局降级。
- 工作线程报告请求提交、确认新窗口、布局应用、已转发网址等状态。网页可访问性和 VS Code 行列显示由对应应用提供，本原型的运行时提示不会用一次系统请求推断网页访问成功。详见 [测试报告](TEST_REPORT_STAGE1.md)。

以下保留阶段 0 的技术调查和后续候选方案。

本文件记录 2026-12-02 的候选架构。API 行为来自官方文档，OneClick 的运行结果以 [开发进度](PROGRESS.md) 为准。

## 启动链路与本地存储

建议先建立短链路：点选任务 → 读取当前设备配置 → 逐项启动 → 在有限等待内确认目标窗口 → 尝试排布 → 返回各项结果。网页交给用户浏览器，文件和目录交给系统默认程序或显式指定的编辑器。运行参数按独立参数传递。同步或导入的数据按目标类型校验，Windows 程序路径及参数由本机用户配置。

- **JSON**适合单用户、少量手动配置任务且单进程写入的原型。建议定义稳定任务 ID 和格式版本，写入同目录临时文件后替换，保留可恢复的上一份文件。并行写入可能丢失更新，Windows 文件占用也可能令替换失败，届时应保留旧文件并反馈错误。 [Python `os.replace`](https://docs.python.org/3/library/os.html#os.replace)
- **SQLite**适合进度记录变多、需要事务或多张关联表的阶段。当前 Python 已可导入 `sqlite3`。未来如切换，保留任务 ID 并做可回滚的迁移；SQLite 内嵌数据库本身不提供跨设备冲突处理。 [SQLite 事务](https://sqlite.org/transactional.html)

## Windows 入口和布局

- **Python + PySide6 Widgets**是首选验证候选。Qt 支持窗口提示与控件，适合快速验证浮层、状态切换和交互。Qt 的绑定和二进制库会影响发行体积与启动表现，下一阶段应测冷启动和空闲内存，分发前核对许可证及所用组件。当前解释器未找到 PySide6。 [Qt for Python 安装说明](https://doc.qt.io/qtforpython-6/gettingstarted.html) · [窗口标志](https://doc.qt.io/qtforpython-6.8/PySide6/QtCore/Qt.html) · [Qt for Python 许可说明](https://doc.qt.io/qtforpython-6/licenses.html)
- **Tkinter**已随当前 Python 可导入，可用于只验证启动和基本置顶的临时探针；透明、托盘、混合 DPI 和设计细节仍需另做适配。**C#/.NET WPF**是 Windows 专用备选，能使用成熟的桌面窗口模型和 Win32 互操作。本机 `dotnet --list-sdks` 无条目，转用 WPF 需要额外的开发工具准备和 C# 维护成本。 [WPF 窗口](https://learn.microsoft.com/en-us/dotnet/desktop/wpf/windows/)
- **Win32 布局**可评估由 `ctypes` 调用 User32，先完成可观察的小型试验。 `GetWindowPlacement` 可读取窗口状态与位置，`SetWindowPos` 可改位置、大小和层级，前台激活另受系统限制。系统打开请求成功也可能只在现有浏览器或 VS Code 中新增标签，启动进程 PID 与实际窗口可能不同。只移动能唯一确定归属于任务的窗口，超时或有歧义时报告“资源已打开，布局未应用”。覆盖重复点击、已有窗口、无关标签与未保存编辑、管理员级窗口、跨屏 DPI、屏幕拔插及可用工作区。预设按屏幕工作区比例表达是候选方案。 [读取窗口位置](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getwindowplacement) · [移动窗口](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowpos) · [激活限制](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setforegroundwindow) · [DPI](https://learn.microsoft.com/en-us/windows/win32/hidpi/high-dpi-desktop-application-development-on-windows)
- **桌面模式与自启动**。初期可评估普通非置顶浮层，实测显示桌面、虚拟桌面和全屏应用后再定义呈现。透明或真正嵌入 Explorer 桌面是不同语义，优先使用受支持的窗口行为。自启动候选为当前用户登录后启动，可显式开关、避免重复实例，不需要系统服务。 [Windows 登录启动项](https://learn.microsoft.com/en-us/windows/win32/setupapi/run-and-runonce-registry-keys)

## 网页、应用和编辑器

- **浏览器**先用手动填写的 URL 恢复任务。需要捕获时再评估 Chromium 扩展的 `activeTab`，由用户显式点击后读取当前页所需字段。该权限不等于后台持续记录；持续捕获和批量标签需要单独评估权限。原生消息桥会增加每台设备的安装和注册成本，可在人工捕获不足时再验证。 [activeTab](https://developer.chrome.com/docs/extensions/develop/concepts/activeTab) · [Native Messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging)
- **ChatGPT**优先验证用户提供的已登录网页会话 URL，包括浏览器配置文件、权限、登录失效和桌面客户端是否有受支持的跳转方式。自带登录状态由浏览器或系统应用管理。避免为数据同步生成公开共享链接，真实会话 URL 默认存在本机，上传须另行确认。 [ChatGPT 共享链接说明](https://help.openai.com/en/articles/7925741-sharing-conversations-and-scheduled-tasks-in-chatgpt)
- **VS Code**可用 CLI 打开目录、工作区及 `--goto` 文件行列。工作区适合描述项目文件夹和相关配置，实时光标需要验证扩展 API，例如 `activeTextEditor`、`selection`。第一阶段验证目录与文件是否进入同一预期窗口，包括空格、中文路径、缺失文件及已有窗口。避免读取编辑器内部缓存或未保存正文。 [VS Code CLI](https://code.visualstudio.com/docs/configure/command-line) · [工作区](https://code.visualstudio.com/docs/editing/workspaces/workspaces) · [扩展 API](https://code.visualstudio.com/api/references/vscode-api)

## iPad：主屏幕入口优先

- **PWA / 主屏幕网页**适合低成本展示任务和启动链接。Safari 支持添加主屏幕入口。需要在用户 iPad 上检查主屏幕打开、离线缓存、登录与会话存续、外部链接和应用跳转。多项资源可提供逐项打开入口，避免把浏览器弹窗和登录行为当成可控环节。部署与安全来源等条件在对应阶段确认。 [iPad Safari 主屏幕入口](https://support.apple.com/en-gb/guide/ipad/ipad8f1f7a29/ipados)
- **快捷指令**可先做可点按的小组件入口，验证用户系统上的 Open App / Open URLs 等实际动作。苹果说明部分动作会离开小组件进入快捷指令，某些动作也可能等待用户输入。苹果文档列有手动并排流程，目前未确认 OneClick 可依赖的通用第三方跨应用布局接口。以用户的 iPad 型号和系统版本验证自动化上限；首个方案保留手动并排。 [快捷指令小组件](https://support.apple.com/en-euro/guide/shortcuts/apd029b36d05/ios) · [iPadOS 26 多任务](https://support.apple.com/en-us/125309)
- **原生 SwiftUI / WidgetKit**适合确实需要专属小组件或原生系统集成时评估。Xcode 需要 macOS 构建环境，另有签名、分发及维护成本。原生应用仍需遵循系统与目标应用支持的跳转及窗口权限。 [WidgetKit](https://developer.apple.com/documentation/widgetkit) · [Xcode 系统要求](https://developer.apple.com/xcode/system-requirements/) · [通用链接](https://developer.apple.com/documentation/xcode/allowing-apps-and-websites-to-link-to-your-content)

## 同步候选与数据边界

- **本地配置与手动导入导出**可先验证同一任务在不同设备上的启动模型。它的使用成本低，不能自动处理双端变更；人工往返步骤由原型试用评估。
- **Supabase Auth + Postgres**是后续在线同步候选，当前无需创建服务。先定义字段白名单、离线更新、版本冲突及删除传播；手机或网页客户端使用Supabase publishable key 和用户会话，按账号使用 RLS 并验证不同账号互不可见、断网后可继续启动本地任务。免费方案有配额和闲置暂停，对持续可用性的影响需在决定启用时重评。 [RLS](https://supabase.com/docs/guides/database/postgres/row-level-security) · [API 密钥](https://supabase.com/docs/guides/getting-started/api-keys) · [官方价格与限制](https://supabase.com/pricing) · [变更日志](https://supabase.com/changelog.md)
- **候选同步字段**为任务 ID、用户批准的任务名称、公开题目引用、必要进度值和版本。设备路径、可执行文件及参数、屏幕几何、私人会话地址默认在设备本地；同步时也应过滤令牌、签名链接和本机路径，禁止自动传播 Cookie、聊天正文及私人文件。两端同时进度更新先保留可恢复结果，具体冲突规则待产品方确认。

## 阶段 3.5 的布局与显示架构

`checkpoint.resources` 继续存放网页或源码断点。`devices.windows.split` 保存主要资源 ID、比例、左右交换、显示器与主动保存的自定义位置。旧数据中的 `checkpoint.layout` 保留兼容读取，启动忽略该字段。普通拖动和自动保存不会改写已选预设。

新浏览器窗口经临时中转标记和精确的原生身份确认。已存在的浏览器窗口要通过扩展核对本机任务绑定、窗口 ID 和独占标签，再根据有效原生归属或一次性标题标记确认 Windows 窗口。VS Code 使用专用任务工作区与原生归属。分屏会复原窗口状态，转换 Windows 外框与 DWM 可见边界，记录实际边界并检查重叠、显示区域和四边误差。原生前移只作用于已确认的两扇窗口，核验再采样窗口内部的实际屏幕命中以识别遮挡。验证失败最多重试两轮，导航后仅允许一次额外纠偏。

仅桌面模式读取 Windows 桌面 Shell 前台身份并控制 OneClick 自己的可见性。贴边模式缩成 7 逻辑像素的入口，离开后短暂延时折叠。显示器工作区由 Win32 提供，面板尺寸、字体和入口位置由 Qt 管理。详见 [GetWindowRect](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-getwindowrect) 和 [DwmGetWindowAttribute](https://learn.microsoft.com/windows/win32/api/dwmapi/nf-dwmapi-dwmgetwindowattribute)。

## 阶段 4 · 设备就地配置与便携边界

`oneclick.portable` 与 `ipad/portable.js` 验证同一 v1 便携文件。`Settings` 的「跨设备」页在预览中逐个批准公开地址。Windows 导入前备份，原 v2 配置、启动和断点机制继续运作。iPad 静态 PWA 由 `ipad/` 提供，设备覆盖地址和学习位置保存在当前网页 App 容器，Service Worker 仅缓存同站工作台外壳。任务链接携带稳定 ID，受当前容器中记录驱动。不设服务端账号、数据存储或自动同步。[字段与恢复](PORTABLE_FORMAT.md) · [iPad 入口](IPAD_STAGE4.md)

候选外部调用只接受已经存在的任务 ID。优先提供结果可核查的 `oneclick launch <id>` 或同源深层链接；本机接口若对接第三方面板，需要授权、最小输入、作用域和审计。保持既有窗口归属判定，拒绝调用方指定任意命令和路径。未来统计可在独立本地数据中记录 `task_id/resource_id`、时间段和来源，按互相覆盖的活动时间合并，结合前台、可见性、媒体播放信号和可调空闲阈值处理低键鼠活动。对接 ActivityWatch 前单独确认数据来源、许可和最小采集范围，本轮没有集成。其本地事件服务 aw-server 使用 MPL-2.0，后续如复用代码或分发组件需分别核查义务。[ActivityWatch 官方仓库](https://github.com/ActivityWatch/activitywatch) · [aw-server 许可证](https://github.com/ActivityWatch/aw-server/blob/master/LICENSE.txt)
