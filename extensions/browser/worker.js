// Sites are touched only after a real launch claim or an explicit activeTab action.
const last = new Map();
const busyTabs = new Set();
let listening = false;

async function api(path, body) {
  const {pair} = await chrome.storage.local.get("pair");
  const match = /^(\d{1,5})\.([A-Za-z0-9_-]{43})$/.exec((pair || "").trim());
  if (!match || +match[1] < 1 || +match[1] > 65535) throw Error("先从 OneClick 设置复制配对码。");
  const headers = {Authorization:"Bearer " + match[2]};
  if (body) headers["Content-Type"] = "application/json";
  const endpoint = path === "control" ? path + "?client=browser" : path;
  let response;
  try {
    response = await fetch("http://127.0.0.1:" + match[1] + "/v2/" + endpoint, {
      method:body ? "POST" : "GET", headers, body:body ? JSON.stringify(body) : undefined,
      cache:"no-store", signal:AbortSignal.timeout(body?.op === "listen" ? 11000 : 2500)
    });
  } catch {
    throw Error("无法连接。请打开 OneClick 后重试。");
  }
  if (!response.ok) throw Error("连接已响应，但此资源或网址已不可记录。");
  return path === "events" ? null : response.json();
}

function hostPattern(url) {
  const site = new URL(url);
  if (!["http:", "https:"].includes(site.protocol)) throw Error("此页面不支持跟踪");
  return site.protocol + "//" + site.hostname + "/*";
}

function safeUrl(value) {
  const url = new URL(value);
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password ||
      /(?:^|[./_-])(oauth2?|oidc|sso|saml|signin|sign-in|login|logout|callback|authorize|authentication)(?:[./_/-]|$)/i.test(url.hostname + decodeURIComponent(url.pathname))) {
    throw Error("登录或授权页面不会存档。");
  }
  const values = [url.searchParams, new URLSearchParams(url.hash.split("?").at(-1).replace(/^#/, ""))];
  for (const params of values) {
    for (const key of params.keys()) {
      if (/token|(?:^|[-_])(code|session|secret|password|signature|assertion|samlresponse|state|ticket|key)(?:$|[-_])|^x-amz-/i.test(key)) {
        throw Error("网址可能含临时凭据，未存档。");
      }
    }
  }
  return url.href;
}

async function snapshot(tab) {
  const [{result}] = await chrome.scripting.executeScript({target:{tabId:tab}, func:() => ({
    url:location.href,
    title:globalThis.oneClickLayoutStamp?.stamp === document.title
      ? globalThis.oneClickLayoutStamp.before : document.title,
    scroll:[Math.max(0, Math.round(window.scrollX)), Math.max(0, Math.round(window.scrollY))]
  })});
  if (!result) throw Error("此页面不支持捕获。");
  safeUrl(result.url);
  return result;
}

function key(tab) { return "bind_" + tab; }

async function getBinding(tab) {
  const name = key(tab);
  return (await chrome.storage.session.get(name))[name];
}

async function removeBinding(tab) {
  last.delete(tab);
  await chrome.storage.session.remove(key(tab));
}

async function replaceBinding(tab, binding) {
  const entries = await chrome.storage.session.get(null);
  const previous = Object.keys(entries).filter(name => name.startsWith("bind_") && name !== key(tab)
    && entries[name].task === binding.task && entries[name].resource === binding.resource);
  await chrome.storage.session.remove(previous);
  await chrome.storage.session.set({[key(tab)]:binding});
  last.delete(tab);
}

async function optionalAccess(binding) {
  return chrome.permissions.contains({origins:[hostPattern(binding.origin)]});
}

async function isCurrent(tab, binding) {
  return !!tab.url && tab.windowId === binding.window && new URL(tab.url).origin === binding.origin;
}

async function sensor(tab) {
  await chrome.scripting.executeScript({target:{tabId:tab}, func:() => {
    if (globalThis.oneClickBoundSensor) return;
    globalThis.oneClickBoundSensor = true;
    const pulse = () => {
      try { chrome.runtime.sendMessage({action:"pulse"}).catch(() => {}); }
      catch { clearInterval(timer); }
    };
    const timer = setInterval(pulse, 2100);
    window.addEventListener("pageshow", pulse);
    window.addEventListener("popstate", pulse);
    document.addEventListener("visibilitychange", pulse);
    pulse();
  }});
}

async function restoreScroll(tab, restore) {
  if (!restore) return;
  await chrome.scripting.executeScript({target:{tabId:tab}, args:restore, func:(href, [x,y]) => {
    if (location.href !== href) return;
    return new Promise((resolve) => {
      const inputs = ["wheel","touchstart","pointerdown","keydown"];
      const deadline = performance.now() + 2800;
      let timer;
      const finish = () => {
        clearTimeout(timer);
        for (const event of inputs) removeEventListener(event, finish);
        resolve();
      };
      const apply = () => {
        if (location.href !== href) { finish(); return; }
        window.scrollTo({left:x, top:y, behavior:"instant"});
        if (Math.abs(scrollX - x) > 2 || Math.abs(scrollY - y) > 2) {
          if (performance.now() < deadline) { timer = setTimeout(apply, 100); return; }
        }
        finish();
      };
      for (const event of inputs) addEventListener(event, finish, {passive:true, once:true});
      apply();
    });
  }});
}

async function ready(tab) {
  const binding = await getBinding(tab.id);
  if (!binding) return;
  if (!tab.url) {
    if (binding.observed && tab.status === "complete") await removeBinding(tab.id);
    return;
  }
  if (binding.marker && tab.url.split("#")[0] === binding.marker) return;
  if (!await isCurrent(tab, binding)) { await removeBinding(tab.id); return; }
  if (binding.mode === "auto" && !await optionalAccess(binding)) return;
  if (binding.restore) {
    await restoreScroll(tab.id, binding.restore);
    if ((await getBinding(tab.id))?.lease !== binding.lease) return;
    await chrome.storage.session.set({[key(tab.id)]:{...binding, restore:null, observed:true}});
  }
  if (!binding.observed && !binding.restore)
    await chrome.storage.session.set({[key(tab.id)]:{...binding, observed:true}});
  await sensor(tab.id);
  ensureListener();
}

async function launched(sender, marker) {
  if (!sender.tab || sender.frameId !== 0 || !/^http:\/\/127\.0\.0\.1:\d+\/[a-f0-9]{32}#oneclick=\d+\.[a-f0-9]{32}$/.test(marker)) return;
  if (sender.url?.split("#")[0] !== marker.split("#")[0]) return;
  const [, suffix] = marker.split("#oneclick=");
  const [port, ticket] = suffix.split(".");
  const {pair} = await chrome.storage.local.get("pair");
  if (!pair || pair.split(".")[0] !== port) return;
  const address = marker.split("#")[0];
  const binding = await api("browser", {op:"claim", ticket, marker:address});
  const current = await chrome.tabs.get(sender.tab.id);
  if (current.windowId !== sender.tab.windowId) return;
  await replaceBinding(current.id, {...binding, marker:address, window:current.windowId, mode:"auto"});
  await ready(current);
}

async function pulse(sender) {
  if (sender.frameId !== 0 || !sender.tab) return;
  const tab = sender.tab.id;
  if (busyTabs.has(tab)) return;
  busyTabs.add(tab);
  try {
    const binding = await getBinding(tab);
    if (!binding || binding.restore || !await isCurrent({...sender.tab, url:sender.url}, binding)) return;
    if (binding.mode === "auto" && !await optionalAccess(binding)) return;
    const control = await api("control");
    const target = control.targets.find(item => item.task === binding.task && item.resource === binding.resource);
    if (!target) { await removeBinding(tab); return; }
    const ticket = control.request?.task === binding.task ? control.request.ticket : null;
    const capture = control.capture;
    const activeInBrowser = capture && sender.tab.active &&
      (await chrome.windows.getLastFocused()).id === sender.tab.windowId;
    if (!target.tracking && !ticket && !activeInBrowser) return;
    const state = await snapshot(tab);
    if (!await isCurrent({...sender.tab, url:state.url}, binding)) return;
    if (activeInBrowser && last.get("capture:" + tab) !== capture) {
      await api("events", {source:"browser", mode:"preview", state});
      last.set("capture:" + tab, capture);
    }
    if (!target.tracking && !ticket) return;
    const signature = JSON.stringify([state, ticket, binding.lease]);
    if (last.get(tab) === signature) return;
    await api("events", {source:"browser", mode:ticket ? "manual" : "auto",
                         task:binding.task, resource:binding.resource, lease:binding.lease, state, ticket});
    last.set(tab, signature);
  } finally { busyTabs.delete(tab); }
}

async function permittedTabs() {
  const entries = await chrome.storage.session.get(null);
  const permitted = new Map();
  for (const [name, binding] of Object.entries(entries)) {
    if (!name.startsWith("bind_") || binding.mode !== "auto" || !await optionalAccess(binding)) continue;
    const id = Number(name.slice(5));
    const tab = await chrome.tabs.get(id).catch(() => null);
    if (tab && await isCurrent(tab, binding)) permitted.set(binding.lease, [tab, binding]);
  }
  return permitted;
}

async function handleFocus(lease, ticket, tab, binding, marker) {
  let success = false;
  let confirmed = false;
  let layoutSafe = false;
  try {
    if (!(await isCurrent(await chrome.tabs.get(tab.id), binding)) ||
        (await getBinding(tab.id))?.lease !== lease || !await optionalAccess(binding)) return;
    confirmed = true;
    // Explicit task launch may select its own tab in the original window, without changing layout.
    await chrome.tabs.update(tab.id, {active:true});
    const current = await chrome.windows.get(binding.window, {populate:true});
    layoutSafe = current.tabs?.length === 1 && current.tabs[0].id === tab.id;
    if (layoutSafe && typeof marker === "string" && /^OneClick [a-f0-9]{32}$/.test(marker)) {
      await chrome.scripting.executeScript({target:{tabId:tab.id},args:[marker],func:(stamp) => {
        const existing = globalThis.oneClickLayoutStamp;
        const before = existing?.stamp === document.title ? existing.before : document.title;
        globalThis.oneClickLayoutStamp = {stamp, before};
        document.title = stamp;
        setTimeout(() => {
          if (globalThis.oneClickLayoutStamp?.stamp !== stamp) return;
          if (document.title === stamp) document.title = before;
          delete globalThis.oneClickLayoutStamp;
        }, 1250);
      }}).catch(() => {});
    }
    await chrome.windows.update(binding.window, current.state === "minimized" ? {state:"normal", focused:true} : {focused:true});
    const focused = await chrome.windows.get(binding.window);
    success = focused.focused && (await chrome.tabs.get(tab.id)).active;
  } finally {
    await api("browser", {op:"focus", lease, ticket, success, confirmed, layoutSafe}).catch(() => {});
  }
}

async function ensureListener() {
  if (listening) return;
  listening = true;
  let capture;
  try {
    while (true) {
      const candidates = await permittedTabs();
      if (!candidates.size) return;
      const response = await api("browser", {op:"listen", leases:[...candidates.keys()], capture});
      for (const [lease, [tab]] of candidates) {
        if (!response.valid.includes(lease)) await removeBinding(tab.id);
      }
      for (const request of response.focus) {
        const entry = candidates.get(request.lease);
        if (entry) await handleFocus(request.lease, request.ticket, ...entry, request.marker).catch(() => {});
      }
      if (response.capture && response.capture !== capture) {
        capture = response.capture;
        const window = await chrome.windows.getLastFocused();
        for (const lease of response.valid) {
          const [tab, binding] = candidates.get(lease);
          const live = await chrome.tabs.get(tab.id).catch(() => null);
          if (!live?.active || live.windowId !== window.id || !await isCurrent(live, binding)) continue;
          await pulse({tab:live, frameId:0, url:live.url}).catch(() => {});
          break;
        }
      }
    }
  } catch {
    setTimeout(ensureListener, 2600);
  }
  finally { listening = false; }
}

async function connect() {
  await api("control").catch(() => {});
  ensureListener();
}

async function action(message, sender) {
  if (message.action === "pulse") return pulse(sender);
  if (message.action === "launch") return launched(sender, message.url);
  if (sender.url !== chrome.runtime.getURL("popup.html")) throw Error("未知请求。");
  if (message.action === "pair") {
    await chrome.storage.local.set({pair: message.value.trim()});
    return api("control");
  }
  if (message.action === "control") return api("control");
  const [current] = await chrome.tabs.query({active:true, currentWindow:true});
  if (!current) throw Error("找不到当前标签页。");
  if (message.action === "site") {
    const binding = await getBinding(current.id);
    return {url:current.url, bound:!!binding, allowed:!!(current.url && /^https?:/.test(current.url) &&
      await chrome.permissions.contains({origins:[hostPattern(current.url)]}))};
  }
  if (message.action === "permission") { await ready(current); return; }
  if (message.action === "unlink") { await removeBinding(current.id); return; }
  const state = await snapshot(current.id);
  if (message.action === "preview") return api("events", {source:"browser", mode:"preview", state});
  if (message.action === "restore") {
    const control = await api("control");
    const target = control.targets.find(item => item.task === message.task && item.resource === message.resource);
    if (!target?.scroll || target.url !== state.url) throw Error("当前地址没有匹配的滚动记录。");
    return restoreScroll(current.id, [target.url, target.scroll]);
  }
  if (message.action !== "bind") throw Error("未知请求。");
  const control = await api("control");
  const target = control.targets.find(item => item.task === message.task && item.resource === message.resource);
  if (target?.origin !== new URL(state.url).origin) throw Error("请为这个任务选择同一网站的资源。");
  const {lease} = await api("browser", {op:"manual", task:message.task, resource:message.resource});
  const binding = {task:message.task, resource:message.resource, origin:target.origin, lease,
                   window:current.windowId, mode:"manual"};
  await api("events", {source:"browser", mode:"manual", task:binding.task, resource:binding.resource, lease, state});
  await replaceBinding(current.id, binding);
  await sensor(current.id);
}

chrome.runtime.onMessage.addListener((message, sender, respond) => {
  action(message, sender).then(data => respond({ok:true, data}))
    .catch(error => respond({ok:false, error:["pulse","launch"].includes(message.action) ? "" : error.message}));
  return true;
});

chrome.tabs.onUpdated.addListener((tab, change, details) => {
  if (!change.url && change.status !== "complete") return;
  ready(details).catch(() => {});
});
chrome.tabs.onRemoved.addListener(tab => { removeBinding(tab).catch(() => {}); });
chrome.permissions.onAdded.addListener(connect);
chrome.permissions.onRemoved.addListener(connect);
chrome.alarms.onAlarm.addListener(connect);
chrome.alarms.create("oneclick-status", {periodInMinutes:.5});
connect();
