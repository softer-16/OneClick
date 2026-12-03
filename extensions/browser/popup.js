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
execute(async () => showTargets(await send("control")), "");
