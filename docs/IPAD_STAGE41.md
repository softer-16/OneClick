
# OneClick iPad 公开预览与真机验收

> 历史记录。系统小组件、本机启动文件、旧直达链接迁移与重新进入工作台，请使用 [阶段 4.2](IPAD_STAGE42.md)。

面向示例试用的预览地址为 [OneClick 公开预览](https://softer-16.github.io/OneClick/)。登记部署结果与实测证据见 [阶段 4.1 报告](TEST_REPORT_STAGE41.md)。

## 逐步验收

每次记录入口实际出现的位置、点击数、额外确认数、是否需要找原网页和系统提示。A 通过后再进入 B。

- **A** 用 iPad Safari 打开公开预览。预期看到 OneClick 和「载入三个示例」。
- **B** 在 Safari 点分享或更多 →「添加到主屏幕」→ 开启「作为网页 App 打开」→ 添加。从主屏幕图标进入，核对「设置 → 入口诊断」显示「独立网页 App」。[Apple 主屏幕安装指南](https://support.apple.com/guide/ipad/open-as-web-app-ipad8f1f7a29/27/ipados/27)
- **C** 长按主屏 OneClick 图标，尝试拖到 Dock。返回其他 App，从屏幕底部轻扫上滑显示 Dock，再点 OneClick。记下能否固定和打开同一个独立入口。[Apple Dock 手势](https://support.apple.com/en-gb/guide/ipad/ipad619935ea/27/ipados)
- **D** 回到已安装的 OneClick，点「载入三个示例」。先试「LeetCode · 爬楼梯」。另两项是 CPython heapq 第 129 行和 Project Gutenberg 的公开书页。
- **E** 在 OneClick 场景页点「复制直接启动链接」。打开「快捷指令」，新建一个指令，在「URL」动作粘贴，再接「打开 URL」。用主屏幕的系统「快捷指令」小组件选择该指令并点一次，记录是否进了 Safari、独立窗口或出现确认。[Apple 小组件指南](https://support.apple.com/en-euro/guide/shortcuts/apd029b36d05/ios)
- **F** 在已安装工作台打开力扣场景，点「设为下一题 · 合并两个有序数组」，再按原小组件。若打开了新题，记下在哪个容器。如果提示找不到场景，对照 Safari 和已安装 App 的「入口诊断」。保持一份任务配置即可。
- **G** 从同一个示例场景打开资料和后面的教学入口。验收可使用未登录的公开站点。教学入口使用 ChatGPT 公共首页。记下每次跳转和额外确认。已有 GPT 私人对话在独立 origin 验证时单独处理。
- **H** 确认诊断显示离线缓存可用后，断网重开 OneClick。检查三场景、复位前的题目、横竖屏及窄窗。外部网页的可用性单独记录。

## 两种快捷指令模板

- **动态任务链接**。复制 [力扣示例的动态任务入口](https://softer-16.github.io/OneClick/?task=10000000000000000000000000000001&open=primary)。这个 URL 只有任务 ID 和启动参数。目标环境读到已配置示例时，按当前保存的首项资源跳转。
- **固定公开入口**。在相同两动作的指令中粘贴 [力扣爬楼梯](https://leetcode.com/problems/climbing-stairs/)。直接打开固定题目，适用于快捷指令进了无数据的 Safari 时。日常动态续学可以从 Dock 或主屏点击现有 OneClick，再点场景。

Apple 文档说明主屏独立网页 App 和浏览器的存储分开。Shortcuts 的「打开 URL」负责打开地址。Apple 公开资料中尚未找到一个稳定受支持的方式，让该动作指定跳转到已安装的 OneClick 网页 App 及其存储容器。Chrome 端到端测试用两个浏览器上下文验证相同任务 ID 的结果差异，真机需要 E、F 实证。若小组件进入无数据容器，保持已安装工作台的配置，在空窗口使用诊断或打开固定示例，避免维护第二份任务。[Apple Web App 与存储](https://developer.apple.com/videos/play/wwdc2023/10120/?time=253) · [Apple 快捷指令链接](https://support.apple.com/guide/shortcuts/open-create-and-run-a-shortcut-apda283236d7/ios)

## 数据与部署边界

同一账户下的 GitHub Pages 项目可共享 `softer-16.github.io` origin。项目路径、Service Worker 的作用域和存储键的前缀用于路由及避免命名冲突。真正的存储隔离需要独立 origin。公开构建只保存是否载入、示例题目选项、主题、密度和最近的公开任务 ID，表单也只提供公开示例选项。真实聊天、账号、文件导入和设备备份使用本机版本，或在授权后用专用 HTTPS 主机名试验。可使用已有域名的独立子域或独立托管分配的主机名，需先确认无其他站点共用。只开放静态外壳，加入用户数据前再核对托管商日志与访问策略。[GitHub Pages 自定义域](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site)

## WidgetKit 升级条件

若真机 C、E 或 F 无法同时满足 Dock 快速访问、直接到任务、一次配置和原入口动态恢复，原生升级的主要价值是系统宿主和可控的任务路由。SwiftUI 应用处理任务 ID，WidgetKit 的小号使用 `widgetURL`，较大尺寸可按任务生成 `Link`。App Intent 选任务、App Group 传递最小快照，现有 OneClick 便携 v1 保持兼容。原生应用照常支持 Dock。自动并排和外部 App 登录另行验证。

Windows 可维护共享协议、编写 Swift 源码及运行跨端测试。原生签名、模拟器和设备安装需要支持的 macOS 与 Xcode。可用已有 Mac，或另行授权 macOS CI 负责构建。设备仍需配置签名与信任。免费 Apple 账号的 Personal Team 能用于自有设备测试，Apple 公布配置描述文件七天到期，并限制 App ID 和设备数。App Groups 等能力应以实际团队配置验证。TestFlight 和正式分发通常需要开发者会员，每年 99 美元或地区等值。本阶段完成路线调查，费用由后续决策确认。[WidgetKit 深链接](https://developer.apple.com/documentation/widgetkit/linking-to-specific-app-scenes-from-your-widget-or-live-activity) · [Xcode 系统要求](https://developer.apple.com/xcode/system-requirements) · [Apple 账号和 Personal Team](https://developer.apple.com/help/account/basics/about-your-developer-account/) · [Apple 会员费用](https://developer.apple.com/help/account/membership/program-enrollment)
