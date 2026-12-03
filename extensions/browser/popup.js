const select = document.querySelector("#target");
const status = document.querySelector("#status");

async function send(action, data = {}) {
  const result = await chrome.runtime.sendMessage({action, ...data});
  if (!result?.ok) throw Error(result?.error || "未收到扩展响应。");
  return result.data;
}

function showTargets(info) {
  const options = (info?.targets || []).filter(item => item.type === "web" || item.type === "chat");
  select.replaceChildren(...options.map(entry => {
    const option = document.createElement("option");
    option.textContent = entry.label;
    option.value = entry.task + "/" + entry.resource;
    return option;
  }));
}

async function execute(operation, success) {
  try { await operation(); status.textContent = success; }
  catch (error) { status.textContent = error.message; }
}

document.querySelector("#pairing").addEventListener("submit", event => {
  event.preventDefault();
  const field = document.querySelector("#pair");
  execute(async () => { showTargets(await send("pair", {value:field.value})); field.value = ""; }, "已连接。");
});
for (const [id, message] of [
  ["preview", "页面已发送，请在 OneClick 捕获列表中确认。"],
  ["bind", "断点已发送。任务开启跟踪后将记录同站导航。"],
  ["restore", "已请求恢复滚动。"],
  ["unlink", "已解除当前页绑定。"],
]) {
  document.querySelector("#" + id).addEventListener("click", () => execute(async () => {
    const [task, resource] = select.value.split("/");
    if ((id === "bind" || id === "restore") && !task) throw Error("请先选择对应任务资源。");
    await send(id, {task, resource});
  }, message));
}
let sitePattern = "";
const allow = document.querySelector("#allow");
const revoke = document.querySelector("#revoke");
async function siteState() {
  const site = await send("site");
  if (!site.url || !/^https?:/.test(site.url)) return;
  const url = new URL(site.url);
  sitePattern = url.protocol + "//" + url.hostname + "/*";
  document.querySelector("#site-state").textContent = site.allowed ?
    (site.bound ? "此网站已授权 · 当前标签已关联" : "此网站已授权 · OneClick 启动时会自动关联")
    : "可仅授权 " + url.hostname + "，或继续使用手动捕获。";
  allow.hidden = site.allowed;
  revoke.hidden = !site.allowed;
}
allow.addEventListener("click", async () => {
  try {
    if (!sitePattern || !await chrome.permissions.request({origins:[sitePattern]})) return;
    await send("permission");
    await siteState();
    status.textContent = "已授权。此网站后续由 OneClick 启动的标签会自动关联。";
  } catch (error) { status.textContent = error.message; }
});
revoke.addEventListener("click", () => execute(async () => {
  if (sitePattern) await chrome.permissions.remove({origins:[sitePattern]});
  await siteState();
}, "已撤销持续权限。"));
execute(async () => { showTargets(await send("control")); await siteState(); }, "");
