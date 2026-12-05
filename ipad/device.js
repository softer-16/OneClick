import {format, validate, localUrl, isId, maxBytes} from "./portable.js";

const key = "oneclick-ipad-v1";
export const backupFormat = "oneclick-ipad-backup";
export const empty = () => ({version:1, tasks:[], device:{}, theme:"system", density:"comfortable", recent:null});

export function deviceState(state) {
  if (!state || state.version !== 1 || !["system","rose","dark"].includes(state.theme)
      || !["compact","comfortable"].includes(state.density)) throw new Error("无法识别工作台配置版本。");
  validate({format, version:1, tasks:state.tasks});
  const tasks = new Map(state.tasks.map(item => [item.id, item]));
  if ((state.recent !== null && !tasks.has(state.recent)) || !state.device ||
      typeof state.device !== "object" || Array.isArray(state.device)) throw new Error("本机配置无效。");
  for (const [taskId, config] of Object.entries(state.device)) {
    const task = tasks.get(taskId);
    if (!task || !config || !config.urls || typeof config.urls !== "object" || Array.isArray(config.urls) ||
        !["primary","choose"].includes(config.mode) || typeof config.note !== "string" ||
        [...config.note].length > 100) throw new Error("本机启动配置无效。");
    const ids = new Set(task.resources.map(item => item.id));
    if (config.first !== null && !ids.has(config.first)) throw new Error("首选入口不存在。");
    for (const [id, value] of Object.entries(config.urls)) {
      if (!ids.has(id) || !isId(id)) throw new Error("本机资源 ID 无效。");
      localUrl(value);
    }
  }
  return state;
}

export function readDevice() {
  const stored = localStorage.getItem(key);
  return stored ? deviceState(JSON.parse(stored)) : empty();
}

export function writeDevice(state) {
  localStorage.setItem(key, JSON.stringify(deviceState(state)));
}

export function readBackup(text) {
  if (new TextEncoder().encode(text).length > maxBytes * 2) throw new Error("备份文件超过 1 MB。");
  const value = JSON.parse(text.replace(/^\uFEFF/, ""));
  if (!value || value.format !== backupFormat || value.version !== 1) throw new Error("备份版本不受支持。");
  const input = deviceState(value.state);
  return {
    version:1, tasks:input.tasks, theme:input.theme, density:input.density, recent:input.recent,
    device:Object.fromEntries(Object.entries(input.device).map(([id, config]) => [
      id, {mode:config.mode, first:config.first, note:config.note, urls:config.urls},
    ])),
  };
}

export const configFor = (state, task) => state.device[task.id] ?? {urls:{}, mode:"primary", note:"", first:null};

export function targetsFor(state, task) {
  const config = configFor(state, task);
  return task.resources.map(resource => ({...resource, url:config.urls[resource.id] ?? resource.link}))
    .filter(resource => resource.url)
    .sort((first, second) => Number(second.id === config.first) - Number(first.id === config.first));
}

export function summaryFor(state, task) {
  const config = configFor(state, task);
  if (config.note) return config.note;
  const first = targetsFor(state, task)[0];
  if (!first) return "在此设备配置学习入口";
  const url = new URL(first.url);
  const pieces = url.pathname.split("/").filter(Boolean);
  let name = "";
  try { name = decodeURIComponent(pieces.at(-1) ?? ""); } catch {}
  if (url.hostname === "github.com" && url.pathname.includes("/blob/")) {
    return name + (/^#L\d+/.test(url.hash) ? " · 第 " + url.hash.slice(2).replace("-L", "–") + " 行" : "");
  }
  if (url.hostname === "leetcode.com" && pieces[0] === "problems" && pieces[1]) return pieces[1].replaceAll("-", " ");
  if (/^(?:www\.)?chatgpt\.com$|^chat\.openai\.com$/.test(url.hostname)) return "已配置教学对话";
  return name && name.length < 44 ? url.hostname + " · " + name : url.hostname;
}
