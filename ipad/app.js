import {release} from "./release.js";
import {isDemo, practice, initialTitle, alternateTitle, readDemo, demoWithExamples, writeDemo, usesAlternate} from "./demo.js";
import {format, localUrl, icons, roles, portableUrl, parsePortable, newId, isId, maxBytes} from "./portable.js";
import {backupFormat, configFor, empty, readBackup, readDevice, summaryFor, targetsFor, writeDevice} from "./device.js";

const find = id => document.getElementById(id);
const workspace = find("workspace");
const dialog = find("dialog");
const content = find("dialog-body");
const input = find("transfer-file");
let state, loadError = "";
try { state = isDemo ? readDemo() : readDevice(); } catch {
  state = empty();
  loadError = "本机记录无法读取。可导入已保存的本机备份。";
}
let onConfirm;
let invoking;
let entryId = null;
const symbols = {web:"↗", chat:"···", code:"‹/›", file:"≡", folder:"▱", app:"▦"};
const query = () => new URLSearchParams(location.search);
const has = (object, key) => Object.hasOwn(object, key);
const announce = message => { find("message").textContent = message; };

function node(tag, text = "", className = "") {
  const element = document.createElement(tag);
  element.textContent = text;
  element.className = className;
  return element;
}

function button(text, action, className = "") {
  const element = node("button", text, className);
  element.type = "button";
  element.addEventListener("click", action);
  return element;
}

function link(text, url, className = "") {
  const element = node("a", text, className);
  element.href = url;
  return element;
}

function label(text, control) {
  const element = node("label", text);
  element.append(control);
  return element;
}

function select(items, current) {
  const element = node("select");
  for (const [id, title] of Object.entries(items)) {
    element.add(new Option(title, id, false, id === current));
  }
  return element;
}

function field(value = "") {
  const element = node("input");
  element.value = value;
  return element;
}

function openDialog(title, confirm, handler) {
  invoking = document.activeElement;
  find("dialog-title").textContent = title;
  find("confirm").textContent = confirm;
  find("form-error").textContent = "";
  content.replaceChildren();
  onConfirm = handler;
  dialog.showModal();
}

function save(next, recovering = false) {
  if (loadError && !recovering) throw new Error(loadError);
  if (isDemo) state = writeDemo(next);
  else {
    writeDevice(next);
    state = next;
  }
  loadError = "";
  render();
}

function remember(task) {
  try {
    if (state.recent !== task.id) save({...state, recent:task.id});
  } catch { announce("当前入口可打开，但本机进度无法保存。"); }
}

function taskLink(task) {
  const url = new URL("./", location.href);
  url.searchParams.set("task", task.id);
  return url.href;
}

function enter(task) {
  const first = targetsFor(state, task)[0];
  if (first && configFor(state, task).mode === "primary") window.open(first.url, "_blank", "noopener,noreferrer");
  entryId = task.id;
  remember(task);
  render();
}

function sceneCard(task) {
  const role = task.icon === "auto" ? task.resources[0].role : task.icon;
  const recent = task.id === state.recent;
  const element = link("", taskLink(task), recent ? "scene recent" : "scene");
  element.dataset.role = role;
  const top = node("div", "", "card-top");
  const icon = node("span", symbols[role], "badge");
  icon.setAttribute("aria-hidden", "true");
  top.append(icon, node("span", recent ? "上次学习" : "↗", "recency"));
  element.append(top, node("strong", task.name), node("small", summaryFor(state, task)));
  element.addEventListener("click", event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    enter(task);
  });
  return element;
}

function copyTask(task) {
  const url = taskLink(task);
  const fallback = () => {
    openDialog("任务链接", "关闭", () => {});
    const control = field(url);
    control.readOnly = true;
    content.append(label("复制场景详情链接", control));
    control.select();
  };
  navigator.clipboard?.writeText ? navigator.clipboard.writeText(url)
    .then(() => announce("已复制任务链接。")).catch(fallback) : fallback();
}

function renderEntry(task) {
  const heading = node("div", "", "heading");
  heading.append(node("h1", task.name), link("所有场景", "./"));
  const entry = node("section", "", "entry");
  entry.append(node("p", summaryFor(state, task)));
  const targets = targetsFor(state, task);
  if (!targets.length) entry.append(node("p", "还没有可以在此设备打开的资源。"));
  const resourceList = node("div", "", "resources");
  targets.forEach((resource, index) => {
    const address = new URL(resource.url);
    const item = link(roles[resource.role] + " · " + address.hostname, resource.url, index ? "action" : "action primary");
    item.target = "_blank";
    item.rel = "noopener noreferrer";
    item.addEventListener("click", () => {
      // Let the link open its external context before re-rendering the launcher.
      setTimeout(() => remember(task), 0);
    });
    item.append(node("span", "↗"));
    resourceList.append(item);
  });
  entry.append(resourceList);
  const actions = node("div", "", "actions");
  if (!isDemo) actions.append(button("编辑场景", () => edit(task), "subtle"));
  if (isDemo && task.id === practice.id) {
    const nextProblem = !usesAlternate(state);
    const nextTitle = nextProblem ? alternateTitle : initialTitle;
    actions.append(button("设为下一题 · " + nextTitle, () => {
      try { save(demoWithExamples(state, nextProblem)); }
      catch { announce("此容器目前无法保存示例设置。"); }
    }, "subtle"));
  }
  actions.append(button("复制场景链接", () => copyTask(task)));
  if (targets.some(item => item.role !== "chat")) {
    actions.append(button("导出小组件配置", () => exportShortcut(task), "subtle"));
  }
  entry.append(actions);
  workspace.append(heading, entry);
}

function diagnosticLink(id) {
  const url = new URL("./", location.href);
  url.searchParams.set("diagnostics", "1");
  if (isId(id)) url.searchParams.set("task", id);
  return url.href;
}

function diagnostics(id) {
  const standalone = navigator.standalone === true || matchMedia("(display-mode: standalone)").matches;
  const target = id || practice?.id;
  const status = node("p", "正在检查离线缓存…");
  const entry = node("section", "", "entry");
  entry.append(node("h1", "入口诊断"), node("p", "显示模式 · " + (standalone ? "独立网页 App" : "浏览器标签页")),
    node("p", "版本 · " + release.build.slice(0, 12)),
    node("p", "当前容器中的示例任务 · " + (target ? (state.tasks.some(task => task.id === target) ? "存在" : "未找到") : "未指定")),
    status, link("返回 OneClick", "./"));
  workspace.append(entry);
  const base = new URL("./", location.href);
  const cacheName = "oneclick-ipad:" + base.pathname + ":" + release.build;
  if (!("caches" in window)) { status.textContent = "离线缓存 · 此环境不可用"; return; }
  caches.match(new URL("./index.html", base).href, {cacheName}).then(shell => {
    status.textContent = "离线缓存 · " + (shell && navigator.serviceWorker?.controller ? "可用" : "尚未准备");
  }).catch(() => { status.textContent = "离线缓存 · 无法读取"; });
}

function render() {
  document.documentElement.dataset.theme = state.theme;
  document.documentElement.dataset.density = state.density;
  workspace.replaceChildren();
  if (query().get("diagnostics") === "1") { diagnostics(query().get("task")); return; }
  const id = entryId;
  if (isId(id)) {
    const task = state.tasks.find(item => item.id === id);
    if (task) { renderEntry(task); return; }
    const missing = node("section", "", "entry");
    missing.append(node("h1", "当前窗口找不到这个场景"),
      node("p", "如果已在主屏幕安装 OneClick，请从主屏幕或 Dock 打开已安装的工作台，继续使用那里的进度。"));
    const actions = node("div", "", "actions");
    actions.append(link("入口诊断", diagnosticLink(id), "action"), link("返回工作台", "./", "action"));
    const sample = isDemo && release.examples.find(item => item.id === id);
    if (sample) {
      const fallback = link("打开固定公开示例", sample.resources[0].link, "action");
      fallback.target = "_blank";
      fallback.rel = "noopener noreferrer";
      actions.append(fallback);
    }
    missing.append(actions);
    workspace.append(missing);
    return;
  }
  const header = node("div", "", "heading");
  header.append(node("h1", "学习场景"));
  if (!isDemo) header.append(button("＋ 新建场景", () => edit(), "primary"));
  workspace.append(header);
  if (!state.tasks.length) {
    const emptyView = node("section", "", "empty");
    if (isDemo) emptyView.append(node("h2", "试用三个公开学习场景"),
      node("p", "建议先安装到主屏幕，再在该入口里载入示例。"),
      button("载入三个示例", () => {
        try { save(demoWithExamples(state)); }
        catch { announce("此容器目前无法保存示例设置。"); }
      }, "primary"));
    else emptyView.append(node("h2", "把下一次学习入口放在这里"),
      node("p", "导入 Windows 的便携场景，或添加此设备可打开的资料和教学对话。"),
      button("导入场景", () => input.click(), "subtle"));
    workspace.append(emptyView);
  } else {
    const grid = node("section", "", "grid");
    grid.setAttribute("aria-label", "场景列表");
    [...state.tasks].sort((a, b) => Number(b.id === state.recent) - Number(a.id === state.recent))
      .forEach(task => grid.append(sceneCard(task)));
    workspace.append(grid);
  }
}

function edit(task) {
  const existing = task ?? {id:newId(), name:"", icon:"auto", resources:[]};
  const oldConfig = configFor(state, existing);
  const name = field(existing.name);
  name.maxLength = 60;
  name.required = true;
  const icon = select(icons, existing.icon);
  const note = field(oldConfig.note);
  note.maxLength = 100;
  note.placeholder = "例如：正在复习双指针的边界情况";
  const mode = select({primary:"直接打开首选资源", choose:"先显示场景资源"}, oldConfig.mode);
  const controls = [];
  const list = node("div");
  openDialog(task ? "编辑场景" : "新建场景", "保存", () => {
    if (!controls.length) throw new Error("请至少添加一个资源。");
    const urls = {};
    const resources = controls.map(({item, role, address}) => {
      if (address.value.trim()) urls[item.id] = localUrl(address.value.trim());
      return {...item, role:role.value};
    });
    const edited = {id:existing.id, name:name.value.trim(), icon:icon.value, resources};
    const tasks = task ? state.tasks.map(row => row.id === task.id ? edited : row) : [...state.tasks, edited];
    const first = controls.find(row => row.first.checked)?.item.id ?? null;
    save({...state, tasks, device:{...state.device, [edited.id]:{urls, first, mode:mode.value, note:note.value.trim()}}});
  });
  function add(item) {
    if (controls.length >= 16) return;
    const role = select(roles, item.role);
    const address = field(oldConfig.urls[item.id] ?? "");
    address.placeholder = item.link ? "留空使用便携地址" : "https://…";
    address.inputMode = "url";
    const first = node("input");
    first.type = "radio";
    first.name = "primary-resource";
    first.checked = oldConfig.first === item.id;
    const group = node("fieldset");
    group.append(node("legend", "资源"), label("用途", role), label("此设备的地址", address), label("首选入口", first));
    if (item.link) group.append(node("p", "便携地址 · " + item.link, "small"));
    const row = {item, role, address, first};
    controls.push(row);
    group.append(button("移除该资源", () => {
      controls.splice(controls.indexOf(row), 1);
      group.remove();
    }));
    list.append(group);
  }
  (existing.resources.length ? existing.resources : [{id:newId(), role:"web"}]).forEach(add);
  content.append(label("场景名称", name), label("图标", icon), label("此设备的学习位置", note),
    label("点击场景时", mode), list, button("＋ 添加资源", () => add({id:newId(), role:"chat"}), "subtle"));
  if (task) content.append(button("删除场景", () => {
    if (!window.confirm("删除此设备上的场景「" + task.name + "」？")) return;
    const device = {...state.device};
    delete device[task.id];
    const recent = state.recent === task.id ? null : state.recent;
    try {
      save({...state, tasks:state.tasks.filter(item => item.id !== task.id), device, recent});
      entryId = null;
      dialog.close();
      render();
    } catch (error) { find("form-error").textContent = error.message; }
  }));
}

function check(text) {
  const checkbox = node("input");
  checkbox.type = "checkbox";
  const row = label("", checkbox);
  row.append(document.createTextNode(text));
  return {checkbox, row};
}

function download(filename, object, limit) {
  const data = JSON.stringify(object, null, 2) + "\n";
  if (new TextEncoder().encode(data).length > limit) throw new Error("文件超过大小上限。");
  const url = URL.createObjectURL(new Blob([data], {type:"application/json"}));
  const anchor = link("", url);
  anchor.download = filename;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

function exportShortcut(task) {
  const targets = targetsFor(state, task);
  const study = targets.find(item => item.role !== "chat");
  const chat = isDemo ? null : targets.find(item => item.role === "chat");
  const filename = "oneclick-" + task.id + ".json";
  openDialog("导出小组件配置", "保存配置", () => {
    const config = {study:study.url, chat:chat?.url ?? ""};
    const file = new File([JSON.stringify(config, null, 2) + "\n"], filename, {type:"application/json"});
    if (navigator.canShare?.({files:[file]})) {
      navigator.share({files:[file]}).catch(error => {
        if (error.name !== "AbortError") download(filename, config, maxBytes);
      });
    } else download(filename, config, maxBytes);
  });
  content.append(node("p", "保存到「我的 iPad」中快捷指令读取的文件夹。换题后保存同名文件并选择替换。"),
    node("p", filename));
  if (chat) content.append(node("p", "文件包含教学对话地址。请保存在本机。"));
  else content.append(node("p", "此配置只打开学习资料。教学对话需要在本机配置。"));
}

function exportPortable() {
  const entries = [];
  openDialog("预览便携导出", "导出已选场景", () => {
    const tasks = entries.filter(entry => entry.choice.checked).map(({task, links}) => ({
      ...task, resources:links.map(({item, value, permit}) => ({
        id:item.id, role:item.role, ...(permit?.checked ? {link:value} : {}),
      })),
    }));
    if (!tasks.length) throw new Error("请选择要导出的场景。");
    download("oneclick-scenes.json", {format, version:1, tasks}, maxBytes);
  });
  content.append(node("p", "请核查要携带的名称与公开地址。设备配置、私密对话和本机地址保留在此设备。"));
  for (const task of state.tasks) {
    const group = node("fieldset");
    const choice = check(task.name);
    group.append(choice.row);
    const config = configFor(state, task);
    const links = task.resources.map(item => {
      const candidate = config.urls[item.id] ?? item.link;
      try {
        const value = portableUrl(candidate);
        const permit = check(roles[item.role] + " · " + value);
        group.append(permit.row);
        return {item, value, permit:permit.checkbox};
      } catch {
        group.append(node("p", roles[item.role] + " · 仅携带用途", "small"));
        return {item};
      }
    });
    entries.push({task, choice:choice.checkbox, links});
    content.append(group);
  }
}

function settings() {
  const theme = select({system:"跟随系统", rose:"玫瑰画册", dark:"深色工作室"}, state.theme);
  const density = select({comfortable:"舒适", compact:"紧凑"}, state.density);
  openDialog("此设备设置", "保存", () => save({...state, theme:theme.value, density:density.value}));
  content.append(label("主题", theme), label("布局密度", density));
  const actions = node("div", "", "actions");
  if (isDemo) {
    actions.append(link("入口诊断", diagnosticLink(state.recent), "action"),
      button("检查并更新", async () => {
        dialog.close();
        try {
          const registration = await navigator.serviceWorker.getRegistration();
          if (!registration) { announce("离线缓存尚未准备。"); return; }
          if (!registration.waiting) await registration.update();
          if (registration.waiting) registration.waiting.postMessage("activate-release");
          else if (registration.installing) announce("新版正在准备，完成后会显示更新入口。");
          else checkController(() => announce("当前已是最新版本。"));
        } catch { announce("暂时无法检查版本，请在联网后再试。"); }
      }, "subtle"));
    content.append(actions);
    return;
  }
  actions.append(button("导出便携场景", () => { dialog.close(); exportPortable(); }, "subtle"),
    button("备份此设备", () => {
      dialog.close();
      openDialog("备份此设备", "保存本机备份", () => {
        if (loadError) throw new Error(loadError);
        download("oneclick-ipad-backup.json", {format:backupFormat, version:1, state}, maxBytes * 2);
      });
      content.append(node("p", "本机备份含此设备任务、外观和本机链接，可能包含私人教学对话。请把文件保存到你控制的位置。"));
    }, "subtle"));
  content.append(actions);
}

async function importFile(file) {
  if (isDemo) throw new Error("公开预览接受内置示例。");
  if (file.size > maxBytes * 2) throw new Error("文件超过 1 MB。");
  const text = await file.text();
  const kind = JSON.parse(text.replace(/^\uFEFF/, ""))?.format;
  if (kind === backupFormat) {
    const backup = readBackup(text);
    openDialog("预览恢复本机备份", "替换此设备数据", () => {
      save(backup, true);
      announce("已恢复本机备份。");
    });
    content.append(node("p", "恢复会替换此设备当前的场景、入口和外观。"));
    for (const task of backup.tasks) content.append(node("p", task.name));
    return;
  }
  const bundle = parsePortable(text);
  const preview = [];
  openDialog("预览导入", "导入已选场景", () => {
    const existing = new Set(state.tasks.map(task => task.id));
    const added = preview.filter(entry => entry.checkbox.checked && !existing.has(entry.task.id)).map(entry => entry.task);
    if (!added.length) throw new Error("没有选择可导入的新场景。");
    save({...state, tasks:[...state.tasks, ...added]});
    announce("已导入 " + added.length + " 个场景。");
  });
  for (const task of bundle.tasks) {
    const group = node("fieldset");
    if (state.tasks.some(existing => existing.id === task.id)) group.append(node("p", task.name + " · 已存在，保留本机配置"));
    else {
      const choice = check(task.name);
      group.append(choice.row);
      preview.push({task, checkbox:choice.checkbox});
    }
    for (const item of task.resources) group.append(node("p", roles[item.role] + " · " + (item.link ?? "需在此设备配置")));
    content.append(group);
  }
}

find("form").addEventListener("submit", event => {
  event.preventDefault();
  try { onConfirm(); dialog.close(); } catch (error) { find("form-error").textContent = error.message; }
});
find("cancel").addEventListener("click", () => dialog.close());
dialog.addEventListener("close", () => { if (!dialog.open && invoking?.isConnected) invoking.focus(); });
find("settings").addEventListener("click", settings);
find("import").hidden = isDemo;
if (isDemo) find("preview-notice").hidden = false;
find("import").addEventListener("click", () => input.click());
input.addEventListener("change", async () => {
  const [file] = input.files;
  input.value = "";
  if (file) {
    try { await importFile(file); } catch (error) { announce("导入失败：" + error.message); }
  }
});
function showWorkspace() {
  if (query().get("diagnostics") === "1") return;
  if (query().has("task") || query().has("open")) history.replaceState(null, "", "./");
  entryId = null;
  render();
}

const requested = query();
if (requested.get("diagnostics") !== "1" && (requested.has("task") || requested.has("open"))) {
  // A deep link shows its scene once. Reload, restore and the app icon use the workspace URL.
  entryId = requested.get("task");
  history.replaceState(null, "", "./");
}
window.addEventListener("popstate", showWorkspace);
window.addEventListener("pageshow", event => {
  if (event.persisted && !dialog.open) showWorkspace();
});
let restoreWorkspace = false;
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") restoreWorkspace = !!entryId && !dialog.open;
  else if (restoreWorkspace) {
    restoreWorkspace = false;
    if (!dialog.open) showWorkspace();
  }
});

render();
if (loadError) announce(loadError);
function checkController(whenCurrent = () => {}) {
  const controller = navigator.serviceWorker?.controller;
  if (!controller) return;
  const channel = new MessageChannel();
  channel.port1.onmessage = event => {
    channel.port1.close();
    if (event.data !== release.build) location.reload();
    else whenCurrent();
  };
  controller.postMessage("release-version", [channel.port2]);
}

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    checkController(() => { if (query().get("diagnostics") === "1") render(); });
  });
  navigator.serviceWorker.register("./sw.js", {updateViaCache:"none"}).then(registration => {
    const updateNotice = () => {
      const update = button("更新并重开", () => registration.waiting?.postMessage("activate-release"), "subtle");
      find("message").replaceChildren(document.createTextNode("新版本已就绪。 "), update);
    };
    checkController();
    if (registration.waiting) updateNotice();
    registration.addEventListener("updatefound", () => {
      const worker = registration.installing;
      worker?.addEventListener("statechange", () => {
        if (worker.state === "installed" && navigator.serviceWorker.controller) updateNotice();
      });
    });
  }).catch(() => announce("离线准备未完成。请确认当前通过 HTTPS 或本机地址访问。"));
} else if (!window.isSecureContext) announce("当前不是安全访问环境，工作台离线缓存不可用。");
