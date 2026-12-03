// activeTab is granted by the browser when the user opens the toolbar action.
const last = new Map();

async function api(path, body) {
  const {pair} = await chrome.storage.local.get("pair");
  const match = /^(\d{1,5})\.([A-Za-z0-9_-]{43})$/.exec((pair || "").trim());
  if (!match || +match[1] < 1 || +match[1] > 65535) {
    throw Error("先在 OneClick 设置中复制配对码。");
  }
  const headers = {Authorization: "Bearer " + match[2]};
  if (body) headers["Content-Type"] = "application/json";
  let response;
  try {
    response = await fetch("http://127.0.0.1:" + match[1] + "/v2/" + path, {
      method: body ? "POST" : "GET", headers, body: body ? JSON.stringify(body) : undefined,
      cache: "no-store", signal: AbortSignal.timeout(2500)
    });
  } catch {
    throw Error("连接失败，请确认 OneClick 正在运行。");
  }
  if (!response.ok) throw Error("请求未通过，请检查配对、资源绑定或网址。");
  return path === "control" ? response.json() : null;
}

async function snapshot(tab) {
  const [{result}] = await chrome.scripting.executeScript({
    target: {tabId: tab},
    func: () => ({
      url: location.href, title: document.title,
      scroll: [Math.max(0, Math.round(window.scrollX)), Math.max(0, Math.round(window.scrollY))]
    })
  });
  if (!result || !/^https?:\/\//.test(result.url)) throw Error("此页面不支持捕获。");
  return result;
}

function key(tab) {
  return "bind_" + tab;
}

async function getBinding(tab) {
  const name = key(tab);
  return (await chrome.storage.session.get(name))[name];
}

async function removeBinding(tab) {
  last.delete(tab);
  await chrome.storage.session.remove(key(tab));
}

async function sensor(tab) {
  await chrome.scripting.executeScript({
    target: {tabId: tab},
    func: () => {
      if (globalThis.oneClickBoundSensor) return;
      globalThis.oneClickBoundSensor = true;
      const pulse = () => {
        try { chrome.runtime.sendMessage({action: "pulse"}).catch(() => {}); }
        catch { clearInterval(timer); }
      };
      const timer = setInterval(pulse, 1600);
      window.addEventListener("pageshow", pulse);
      document.addEventListener("visibilitychange", pulse);
    }
  });
}

async function pulse(sender) {
  if (sender.frameId !== 0 || !sender.tab) return;
  const tab = sender.tab.id;
  const binding = await getBinding(tab);
  if (!binding || binding.origin !== new URL(sender.url).origin) return;
  const control = await api("control");
  const target = control.targets.find(item => item.task === binding.task && item.resource === binding.resource);
  if (!target) { await removeBinding(tab); return; }
  const ticket = control.request?.task === binding.task ? control.request.ticket : null;
  if (!target.tracking && !ticket) return;
  const state = await snapshot(tab);
  if (new URL(state.url).origin !== binding.origin) return;
  const signature = JSON.stringify([state, ticket]);
  if (last.get(tab) === signature) return;
  await api("events", {source:"browser", mode:ticket ? "manual" : "auto",
                       task:binding.task, resource:binding.resource, state, ticket});
  last.set(tab, signature);
}

async function action(message, sender) {
  if (message.action === "pulse") return pulse(sender);
  if (sender.url !== chrome.runtime.getURL("popup.html")) throw Error("未知请求。");
  if (message.action === "pair") {
    await chrome.storage.local.set({pair: message.value.trim()});
    return api("control");
  }
  if (message.action === "control") return api("control");
  const [current] = await chrome.tabs.query({active:true, currentWindow:true});
  if (!current) throw Error("找不到当前标签页。");
  if (message.action === "unlink") {
    await removeBinding(current.id);
    return;
  }
  const state = await snapshot(current.id);
  if (message.action === "preview") return api("events", {source:"browser", mode:"preview", state});
  if (message.action === "restore") {
    const control = await api("control");
    const target = control.targets.find(item => item.task === message.task && item.resource === message.resource);
    if (!target?.scroll || target.url !== state.url) throw Error("当前地址没有匹配的滚动记录。");
    await chrome.scripting.executeScript({target:{tabId:current.id}, args:target.scroll,
                                          func:(x, y) => window.scrollTo(x, y)});
    return;
  }
  if (message.action !== "bind") throw Error("未知请求。");
  const binding = {task:message.task, resource:message.resource, origin:new URL(state.url).origin};
  await api("events", {source:"browser", mode:"manual", task:binding.task, resource:binding.resource, state});
  await chrome.storage.session.set({[key(current.id)]:binding});
  await sensor(current.id);
}

chrome.runtime.onMessage.addListener((message, sender, respond) => {
  action(message, sender).then(data => respond({ok:true, data}))
    .catch(error => respond({ok:false, error:message.action === "pulse" ? "" :
       (String(error.message).includes("ERR") ? "无法捕获此页面。" : error.message)}));
  return true;
});

chrome.tabs.onUpdated.addListener((tab, change, details) => {
  if (change.status !== "complete") return;
  getBinding(tab).then(async binding => {
    if (!binding) return;
    if (!details.url || new URL(details.url).origin !== binding.origin) {
      await removeBinding(tab);
      return;
    }
    await sensor(tab);
  }).catch(() => {});
});
chrome.tabs.onRemoved.addListener(tab => { removeBinding(tab).catch(() => {}); });
