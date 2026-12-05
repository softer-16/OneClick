# iPad 入口与真机验收


## 阶段 4.1 的已部署入口

在真实 iPad 上从 [OneClick 公开预览](https://softer-16.github.io/OneClick/) 开始，只使用内置的三个公开示例。主屏、Dock 和快捷指令的新流程及判定见 [阶段 4.1 真机验收](IPAD_STAGE41.md)，公开部署和浏览器验证覆盖见 [阶段 4.1 验收报告](TEST_REPORT_STAGE41.md)。


本轮先交付 PWA、任务深层链接和系统「快捷指令」小组件配置方案。浏览器测试和 Apple 官方确认范围见 [阶段 4 验收](TEST_REPORT_STAGE4.md)。iPad 主屏、Dock 和小组件的实际运行需在真机上记录。

## 三种入口

| 入口 | 现有实现 | 指定任务与日常路径 | 真机需核实 |
| --- | --- | --- | --- |
| A · 主屏幕小组件 | 使用 Apple 系统「快捷指令」小组件。小号显示所选的一个指令，较大尺寸显示所选文件夹中的前几个指令，排序由快捷指令文件夹决定。 | 配好一个任务指令后，点小组件里的任务。优先试 OneClick 直接链接。若它落入无任务的浏览器容器，使用指令直接打开该任务的公开资料，或在 PWA 准备好资源后使用完整入口。 | 小组件点按能否绕过快捷指令界面和确认，是否进入已安装的 OneClick，尺寸对应实际任务数，首屏和到学习页面的时间。快捷指令小组件显示静态指令名称和图标，无法显示 OneClick 动态断点。 |
| B · Dock | Apple 支持在其他 App 内从底部滑出 Dock 并启动其中的项目。主屏网页 App 图标能否在该台 iPad 拖入 Dock 作为单独图标需尝试。 | 预期为唤出 Dock、点 OneClick、点场景。Dock 图标进入工作台。需要直接到指定任务时用小组件或独立任务快捷指令。 | 是否能固定并启动，Safari、ChatGPT 前台两条路径，是否启动独立网页 App，Dock 动作及耗时。 |
| C · 独立应用图标 | Safari「添加到主屏幕」并启用「作为网页 App 打开」，项目提供图标、standalone manifest、独立宫格和离线外壳。 | 首次安装后从主屏点 OneClick，再点场景。选「直接打开首选资源」时，浏览器链路打开首资源并保留场景页供教学对话使用。 | 安装是否需额外许可，首资源实际落到 Safari 还是独立窗口，对话登录状态和焦点，启动耗时及离线冷开。 |

桌面小组件由 Apple 系统提供。项目没有制作网页内 Widget 替身。Dock 由 iPadOS 管理，其他 App 内按系统手势唤出。入口日常操作数是真机待测的目标，测试时记录首装步骤、手动查找、确认、无关页面和点击到资源可读的秒数。网络延迟和已登录状态单独记录。

官方依据：[配置快捷指令小组件](https://support.apple.com/en-euro/guide/shortcuts/apd029b36d05/ios) · [安装 iPad 网页 App](https://support.apple.com/en-ca/guide/ipad/ipad8f1f7a29/ipados) · [Dock 和应用切换](https://support.apple.com/en-gb/guide/ipad/ipad619935ea/27/ipados) · [主屏图标管理](https://support.apple.com/en-gb/guide/ipad/ipadf6ea1ce5/27/ipados/27)

## 启动与测试地址

Windows 本机双击 [OneClick-iPad.cmd](../OneClick-iPad.cmd)，或在项目根目录运行 `py -3 -m http.server 8765 --bind 127.0.0.1 --directory ipad` 后访问 `http://127.0.0.1:8765/`。回环地址对本机浏览器可用，对 iPad 指向 iPad 自己。真机需要另行获准的 HTTPS 静态地址。可复用自管 HTTPS 静态目录，或在受控内网使用 iPad 系统已信任的证书。普通局域网 HTTP 不具备本轮所需的 Service Worker 安全环境。无需后端数据库，既有静态主机通常无新增费用。本轮未创建外部站点、隧道或公开部署。

在获准地址只映射 `ipad/` 文件。首次 HTTPS 联网安装并打开，让离线外壳完成缓存。示例文件 `examples/portable.json` 可通过文件传递，在**安装的网页 App 内**选择「导入」。工作台缓存自己的资源，各任务外部页面还依赖目标站点、网络与登录。清除网站数据、系统回收或更换站点 origin 可能使设置和任务消失，可主动下载本机备份。更新外壳后应关闭旧 OneClick 页或窗口再打开，并抽测离线。稳定路径下的旧任务 ID 可继续使用。

## 快捷指令模板 · 首次配置

1. 在 OneClick 的任务启动页选择「复制场景链接」或「复制直接启动链接」。
2. 在苹果「快捷指令」中创建指令，添加「URL」并粘贴，再添加「打开 URL」。用任务名称命名，先运行一次验证。多任务时把常用指令放到一个 OneClick 文件夹。
3. 长按 iPad 主屏空白 → 添加「快捷指令」小组件 → 选尺寸 → 编辑并选择该指令或文件夹。也可在快捷指令详情中选择「添加到主屏幕」。

`<站点>/?task=<32 位 ID>` 进入该任务的独立资料页，绕开完整宫格。附加 `&open=primary` 解出本地的最新首选资源并在同标签导航。原来的教学对话、本机路径、会话和令牌都不写进这两个链接。任务更新链接或学习位置时仍可使用同一个 ID。若快捷指令把链接交给 Safari 而不是已安装的网页 App，二者的本地数据可能隔离。首次对照运行这两种入口。设备陌生容器会提示找不到场景。最短降级路径是用小组件指令直接打开公开资源，或用完整 PWA 入口从本机资料页点教学对话。自行配置私人对话时优先存于 OneClick 的设备设置，避免复制到可能通过 iCloud 同步的快捷指令。[新增主屏快捷指令](https://support.apple.com/en-lamr/guide/shortcuts/apd735880972/ios) · [WebKit 关于主屏网页 App 的说明](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/)

## 真机验收步骤

1. 用 Safari 打开已授权 HTTPS 地址，安装并在主屏独立打开。导入三个示例。各设一个首资源，对话链接仅在设备内配置。分别试 LeetCode、GitHub 文件行号、公开学习资料与原 GPT 账号链接。
2. 从 OneClick、任务快捷指令和系统小组件各启动一次。修改 LeetCode 地址，重按旧指令。记录实际目标、是否开了快捷指令/Safari、提示次数、是否先经过宫格及秒数。真实对话以账号授权访问结果为准。
3. 尝试从主屏长按拖 OneClick 到 Dock。在 Safari 与 ChatGPT 分别唤出 Dock 并点击。若无法固定或不能进入同一容器，记录现象，改用主屏/快捷指令小组件，勿将其记为 Dock 通过。
4. 回到场景页打开第二个资源。在支持的 iPadOS 上按系统的窗口化 App 或 Stage Manager 手动并排。应用每次只自动导航首资源，剩余资源逐项打开。多标签不代表分屏，首版不请求自动排窗口。[iPad 手动并排](https://support.apple.com/en-us/125309)
5. 关闭网络后重新打开工作台，检查已导入任务、Rose/深色、横竖屏和窄窗。重启 iPad 后复测。外页断网打不开时，单独记录。

## 原生升级选择

- PWA + 系统快捷指令适合 Windows 开发与低成本快速试验。优点是同一仓库维护、标准 HTTPS 分发和低安装步骤。短板为存储容器、启动跳转和动态 Widget 限制。
- SwiftUI App + WidgetKit 是后续正式系统小组件方案。小号用 `widgetURL` 指定任务或继续最近学习，中/大号用各自的 `Link` 指向相同 ID。App Intents 供任务选择，App Group 共享最小快照，WidgetKit Timeline 更新实际断点和最近任务。打开 App 后只解析已保存任务，根据支持情况启动外部资源。Widget 的时间线受系统预算管理，仍需验证跨 App 并排和刷新。先在支持的 macOS/Xcode 上做签名真机试验，再决定分发。Personal Team 有本机测试限制，正式分发会员通常为每年 99 美元或当地价格，且需要自己的签名与审核流程。
- Flutter/React Native 等可复用工作台，但 Widget 扩展通常仍需 Apple SDK + 原生目标及签名。没有 Mac 时可在授权后评估 macOS CI 编译，设备安装仍需签名和真机，现阶段无采购理由。

依据：[WidgetKit 任务深链接](https://developer.apple.com/documentation/widgetkit/linking-to-specific-app-scenes-from-your-widget-or-live-activity) · [Xcode 系统要求](https://developer.apple.com/xcode/system-requirements) · [Apple 开发者会员与费用](https://developer.apple.com/help/account/membership/program-enrollment)
