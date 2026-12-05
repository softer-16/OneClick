export const format = "oneclick-portable";
export const maxBytes = 512000;
export const roles = {web:"网页", chat:"教学对话", code:"源码", file:"资料", folder:"目录", app:"应用"};
export const icons = {auto:"自动", ...roles};
export const isId = value => typeof value === "string" && /^[a-f0-9]{32}$/.test(value);
export const newId = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2, "0")).join("");

export function portableUrl(value) {
  const invalid = () => { throw new Error("仅可携带安全的公开 HTTPS 地址，GitHub 文件可携带行号锚点。"); };
  if (typeof value !== "string" || value.length < 1 || value.length > 2048 || /[\x00-\x20\x7f\\?]/.test(value)) invalid();
  let url, path;
  try {
    url = new URL(value);
    path = decodeURIComponent(url.pathname);
  } catch { invalid(); }
  const host = url.hostname;
  const authority = value.match(/^https:\/\/([^/#]+)/i)?.[1];
  if (!authority || authority.toLowerCase() !== host || !/^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/.test(host) ||
      /(?:^|\.)(?:local|localhost|internal|test|invalid|example|home\.arpa|chatgpt\.com|chat\.openai\.com)$/.test(host) ||
      /%25|%2f|%5c|%3f|%23/i.test(value.split("#")[0]) || /[\x00-\x20\x7f;\\]/.test(path) ||
      /(?:^|\/)(?:account|auth|callback|invite|login|oauth|session|share|signin|token)(?:\/|$)/i.test(path) ||
      /(?:^|\/)[a-z0-9_-]{24,}(?:\/|$)/i.test(path)) invalid();
  if (value.includes("#") && !(host === "github.com" && url.pathname.includes("/blob/") &&
      /^#L[1-9]\d{0,6}(?:-L[1-9]\d{0,6})?$/.test(url.hash))) invalid();
  return value;
}

function fields(value, required, optional = []) {
  if (!value || typeof value !== "object" || Array.isArray(value) ||
      !required.every(key => Object.hasOwn(value, key)) ||
      Object.keys(value).some(key => !required.includes(key) && !optional.includes(key))) {
    throw new Error("便携文件含缺失或未支持的字段。");
  }
}

export function validate(data) {
  fields(data, ["format", "version", "tasks"]);
  if (data.format !== format || data.version !== 1) throw new Error("不支持该便携文件版本。");
  if (!Array.isArray(data.tasks) || data.tasks.length > 100) throw new Error("便携文件最多包含 100 个场景。");
  const taskIds = new Set();
  for (const task of data.tasks) {
    fields(task, ["id", "name", "icon", "resources"]);
    if (!isId(task.id) || taskIds.has(task.id) || typeof task.name !== "string" || task.name !== task.name.trim() ||
        [...task.name].length < 1 || [...task.name].length > 60 || /[\x00-\x1f\x7f]/.test(task.name) ||
        typeof task.icon !== "string" || !Object.hasOwn(icons, task.icon)) {
      throw new Error("场景重复，或名称、图标、ID 不合法。");
    }
    taskIds.add(task.id);
    if (!Array.isArray(task.resources) || task.resources.length < 1 || task.resources.length > 16) {
      throw new Error("每个场景须有 1 至 16 个资源。");
    }
    const resourceIds = new Set();
    for (const item of task.resources) {
      fields(item, ["id", "role"], ["link"]);
      if (!isId(item.id) || resourceIds.has(item.id) || typeof item.role !== "string" || !Object.hasOwn(roles, item.role)) {
        throw new Error("资源重复或用途不受支持。");
      }
      resourceIds.add(item.id);
      if ("link" in item) portableUrl(item.link);
    }
  }
  return data;
}

export function parsePortable(text) {
  if (new TextEncoder().encode(text).length > maxBytes) throw new Error("便携文件超过 500 KB。");
  return validate(JSON.parse(text.replace(/^\uFEFF/, "")));
}

export function localUrl(value) {
  if (typeof value !== "string" || value.length > 4096 || /[\x00-\x20\x7f\\]/.test(value)) throw new Error("请输入完整的 HTTPS 地址。");
  let url;
  try { url = new URL(value); } catch { throw new Error("请输入完整的 HTTPS 地址。"); }
  if (url.protocol !== "https:" || !/^https:\/\//i.test(value) || url.username || url.password) {
    throw new Error("设备链接仅支持不含登录凭据的 HTTPS 地址。");
  }
  const fragment = new URLSearchParams(url.hash.replace(/^#/, ""));
  const sensitive = /^(?:access.token|refresh.token|auth.token|token|id.token|api.key|password|authorization|session(?:.id)?|signature|sig|code|x-amz-.*)$/i;
  if ([...url.searchParams.keys(), ...fragment.keys()].some(key => sensitive.test(key))) {
    throw new Error("地址包含疑似授权参数。请改用已登录后可正常打开的页面链接。");
  }
  return url.href;
}
