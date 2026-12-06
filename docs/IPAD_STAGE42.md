# 阶段 4.2 | iPad 小组件与任务切换

## 系统入口与本机配置

日常入口采用苹果的「快捷指令」小组件。为任务建立同名快捷指令并放进一个「OneClick」文件夹，在主屏添加中号或大号「快捷指令」小组件，编辑小组件并指定该文件夹。选用能完整显示任务按钮的尺寸。首次运行可能需要授予文件和打开链接权限。配置完成后，点具体任务直接运行，动作中无需加入菜单或打开 OneClick 工作台。该路径依赖 iPad 实机验证。 [苹果小组件说明](https://support.apple.com/guide/shortcuts/run-shortcuts-from-the-home-screen-widget-apd029b36d05/ios)

场景详情中的「导出小组件配置」生成固定名称的 `oneclick-<场景 ID>.json`。文件只有两个字符串字段。优先将它保存到「文件 → 我的 iPad → OneClick」，避开 iCloud Drive 和共享文件夹。公开预览只导出示例题目，`chat` 留空。本地工作台使用第一个可用的非对话资源和第一个已配置的教学对话。已有私人任务留在原有本机环境中。

```json
{
  "study": "https://leetcode.com/problems/climbing-stairs/",
  "chat": ""
}
```

私人配对在 iPad 本地文件填写。个人账户登录后，从正在使用的 ChatGPT 对话复制原始地址给 `chat`，保留完整的对话路径，使用以前能在 Safari 打开的原始链接。避免创建公开分享。若只用公开预览，可在 iPad 本地创建同结构的私人 JSON 文件，例如使用一个临时「文本 → 存储文件」快捷指令，存到「我的 iPad」后移除该临时指令中的私人值。小组件的正式指令只持有文件路径，配置文件独立于 Safari 和网页 App 的存储容器。 [ChatGPT 分享链接说明](https://help.openai.com/en/articles/7925741-sharing-conversations-and-scheduled-tasks-in-chatgpt)

换题或更新对话时，重新导出并替换同名文件。固定路径的快捷指令无需编辑。Safari 下载若自动加编号，通过「文件」替换原文件。网站的本地存储不会自动写入苹果「文件」，因此替换文件是当前续学流程的一步。从小组件发起也不会自动回写网页 App 的「上次学习」标记。

## 可复用快捷指令模板

先制作一条通用指令「OneClick 启动场景」，再为每个任务建立一个两步入口。这份动作模板可直接照填。Windows 无法通过 Apple 快捷指令导出签名文件，本次没有可导入的已签名 `.shortcut` 或 iCloud 链接。Apple 支持从 iPad 上的快捷指令导出已验证的文件；如后续需要分发，先在设备用虚构参数制作通用模板，再按实际授权导出。 [苹果快捷指令分享和验证](https://support.apple.com/en-gb/guide/shortcuts/apdf01f8c054/ios)

1. 通用指令的输入是文件名。用「从文件夹获取文件」选择「我的 iPad → OneClick」，路径取「快捷指令输入」，关闭文档选择器。接「从输入获取词典」，分别读取 `study`、`chat`。
2. 「打开 URL」使用 `study`。若该动作允许指定浏览器，选择 Safari；否则本试验需以 Safari 为默认浏览器。公开示例的 `chat` 为空时，结束捷径，网页保持正常打开。
3. 有 `chat` 时，先运行「打开 App → Safari」，展开「窗口位置与大小」设为「左侧」，然后用「打开 URL」传入完整的 `chat`，等候目标 App 接收 URL。
4. **验证确认 GPT 对话 URL 由 ChatGPT App 接管后**，接「打开 App → ChatGPT → 窗口位置与大小：右侧」。若重开 App 切换了对话，试反向顺序：先布置 Safari 左／ChatGPT 右，再分别打开 URL，观察哪一步改变窗口或对话。可从编辑器单步运行核对。若 URL 最后落到 Safari，此组合不能宣称双窗口，停在手动并排或另选浏览器验证。
5. 每个任务的入口仅含「文本」填其固定 JSON 文件名，再加「运行快捷指令 → OneClick 启动场景」，输入接文本。把任务入口放在小组件的 OneClick 文件夹。通用指令可以保留在文件夹之外。

可尝试用已登录的两个不同浏览器做网页组合。第二款浏览器要有受支持的定向 URL 动作，并通过实测确认打开同一私人对话。默认浏览器中的两个标签、两个重叠窗口、ChatGPT 首页、登录提示及历史列表都不能计为通过。

### 版本、系统模式和原生备选

- MacStories 的原始实验已经更正，`Open App → Window Location & Size` 在 iPadOS 26 的版本周期内出现，提供 Left / Right 等位置。公开资料未厘清引入的具体小版本。用用户设备当前版本与「窗口化 App」模式验收，iPadOS 27 也需独立试验。旧系统优先在动作搜索中检查是否存在可用的 `Split Screen Apps`，有则单独验证应用与深层 URL；系统无相应动作时保留双开后的手动并排。外接键盘也可用苹果的当前与最近窗口左右排列快捷键。 [MacStories 作者实测和版本更正](https://www.macstories.net/notes/ipados-27-finally-lets-you-automate-window-placement-with-shortcuts/) · [苹果窗口化 App](https://support.apple.com/en-us/125309) · [苹果 iPad 键盘快捷键](https://support.apple.com/en-ke/102393)
- 系统快捷指令文件夹可以承载多个真实小组件按钮。若实机证明操作要二次选场景，或文件授权无法做到一次配置，原生最小验证范围为 SwiftUI 宿主 + 中号 WidgetKit + 两个不同的本机任务链接。先在受支持的 macOS 和 Xcode 用模拟器验证渲染和路由，再用 Personal Team 签名直装测试允许的能力。Personal Team 的配置、App ID 和设备有限制，有效期可能只适合短期验证；正式分发再评估会员与本地费率。原生宿主也需独立验证第三方 URL 和跨 App 窗口行为。当前 Windows 无 Xcode 或 iPadOS 模拟器。 [Xcode 系统要求](https://developer.apple.com/xcode/system-requirements/) · [WidgetKit 多区域链接](https://developer.apple.com/documentation/widgetkit/linking-to-specific-app-scenes-from-your-widget-or-live-activity) · [Apple 帐号与签名能力](https://developer.apple.com/help/account/basics/about-your-developer-account)

## 工作台入口与验收

工作台的主屏／Dock 入口使用站点根地址。场景详情链接只消费一次，旧 `open=primary` 地址也先显示场景资源。打开资源始终请求独立浏览上下文，工作台恢复前台时显示场景列表。若旧版本已经让已安装的入口卡在第三方页面，单独建一个「OneClick 首页」快捷指令，打开站点根地址。这个入口可能启动独立 Safari 容器，不能代替装有原任务数据的网页 App。可以先在原网页 App 返回 OneClick 根地址并更新缓存，无须清除站点数据。

- **A** 点系统小组件的任一具体任务，核对没有选场景菜单。替换配置文件后再点同一个按钮，核对打开新链接。
- **B** 记录系统版本、两侧实际 App、两个页面标题和边界。首次运行先验证 URL 是否接管正确，再观察重排动作是否保留同一 GPT 对话。只有两个目标同时可见且各占一侧才计为自动并排。证据截图先在本机遮住私人信息。
- **C** 资料打开后点主屏或 Dock 的 OneClick，核对完整场景列表和原来的进度，打开第二项任务。再测试从带有旧 `open=primary` 的入口返回、挂起后恢复和离线重开，核对数据仍在。

请真机验收从一个动作开始：打开 iPad「快捷指令」，新建一个测试快捷指令，加入并展开「打开 App」。只回报是否看到「窗口位置与大小」，以及可选项中有没有「左侧」「右侧」。继续测试之前不需要给出私人链接。
