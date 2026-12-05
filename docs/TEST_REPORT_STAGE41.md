
# OneClick 阶段 4.1 部署验收

## 本机测试

- 阶段 4 的 41 项 Windows 自动化回归通过。原本地 PWA 仍通过场景编辑、导入导出、备份恢复与离线测试。
- `tests.ipad_pages_smoke` 按 `/OneClick/` 子路径验证 manifest 的 `start_url`、`scope` 和 `id`、图标、Service Worker 控制范围及稳定场景链接。使用两个独立 Chromium 上下文，一个保存了示例进度，另一个显示「当前窗口找不到这个场景」及固定公开示例入口。
- 在已保存示例的上下文更换题目，同一任务链接指向新目标。更新前曾暴露页面重载与 worker 切换的时序差异。加入控制器版本校验和显式更新入口后，旧版本继续完整运行，新版本激活后原示例设置保留。断网验证新外壳并检查旧 OneClick 缓存清除，独立项目缓存保留。
- 构建将 CSS、JavaScript 与图标导向当前提交的目录。Service Worker 核对 HTML 版本和 manifest 图标目录后，才让更新进入候选状态。公网构建使用样本白名单。站点只保存少量示例选项。

## 真机状态

Safari 首访、主屏幕独立窗口、Dock、快捷指令小组件与转到外部资源的点击和许可次数，以及断网重启均待用户用一台 iPad 验收。Chromium 的独立上下文验证由入口诊断呈现，不证明 iPadOS 如何选择浏览容器。完整顺序见 [阶段 4.1 真机步骤](IPAD_STAGE41.md)。

## 复跑

在已有 Playwright/Chromium 环境运行。Windows 现有项目 QA 可使用 `.qa/pw` 和 `.qa/browsers`。

```powershell
.venv\Scripts\python.exe -m tests.ipad_pages_smoke
$env:ONECLICK_QA_PUBLIC_URL = 'https://softer-16.github.io/OneClick/'
.venv\Scripts\python.exe -m tests.ipad_pages_smoke
```

## 首次实际部署

GitHub Pages 采用 Actions 来源，HTTPS 已强制启用。运行 [47519934375](https://github.com/softer-16/OneClick/actions/runs/47519934375) 完成且结论为 success，发布提交为 [280749e](https://github.com/softer-16/OneClick/commit/280749e074b97dbe76e347a82bb77609e1bd0cd2)。在真实 [HTTPS 预览地址](https://softer-16.github.io/OneClick/) 上，从新 Chromium 配置确认安全上下文、返回当前版本 HTML、manifest 与安装图标请求成功、Service Worker 仅控制 `/OneClick/`。随后测得改题后原入口仍可解析、独立浏览器上下文显示回退页、断网仍可刷新工作台。外部学习站点在浏览器测试中使用受控响应，设备容器及导航需真机验收。

## 线上版本迁移

第二次部署对应提交 [dafeb8a](https://github.com/softer-16/OneClick/commit/dafeb8a5365da0ec2a95904dad3a86774b1bbcbb)，[Actions 运行 47520275904](https://github.com/softer-16/OneClick/actions/runs/47520275904) 已成功完成。保留已更换示例题目的旧版 Chromium 窗口，等待同一 HTTPS 地址的 HTML、Service Worker 和 manifest 更新。当窗口重新加载且新 worker 仍在等待时，旧版页面和资源继续完整运行。选择「检查并更新」后，浏览器切换到新版本。断网重开仍加载新版，并保留更换后的示例题目及同 origin 的无关测试缓存。iPad 的相同操作待真机验收。
