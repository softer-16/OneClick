const vscode = require("vscode");
const fs = require("node:fs/promises");
const path = require("node:path");
const http = require("node:http");

async function api(endpoint, body) {
  let pair;
  try {
    const file = process.env.ONECLICK_BRIDGE_FILE || path.join(process.env.LOCALAPPDATA, "OneClick", "bridge.json");
    pair = JSON.parse(await fs.readFile(file, "utf8"));
  } catch {
    throw Error("OneClick 尚未建立本机连接。");
  }
  if (!Number.isInteger(pair.port) || pair.port < 1 || pair.port > 65535 ||
      !/^[A-Za-z0-9_-]{43}$/.test(pair.token)) throw Error("配对配置不正确。");
  const data = body ? Buffer.from(JSON.stringify(body)) : null;
  return new Promise((resolve, reject) => {
    const headers = {Authorization:"Bearer " + pair.token};
    if (data) Object.assign(headers, {"Content-Type":"application/json", "Content-Length":data.length});
    const req = http.request({host:"127.0.0.1", port:pair.port, path:"/v2/" + endpoint + (endpoint === "control" ? "?client=vscode" : ""),
                              method:data ? "POST" : "GET", headers}, response => {
      let text = "";
      response.setEncoding("utf8");
      response.on("data", chunk => { text += chunk; });
      response.on("end", () => {
        if (response.statusCode < 200 || response.statusCode >= 300) {
          reject(Error("请求未通过，请确认工作区已绑定到对应资源。"));
          return;
        }
        try { resolve(text ? JSON.parse(text) : null); }
        catch { reject(Error("收到无效的 OneClick 响应。")); }
      });
    });
    req.setTimeout(2200, () => req.destroy());
    req.on("error", () => reject(Error("连接失败，请确认 OneClick 正在运行。")));
    req.end(data);
  });
}

function snapshot() {
  const editor = vscode.window.activeTextEditor;
  if (!editor || editor.document.uri.scheme !== "file") throw Error("请先打开本地代码文件。");
  const active = editor.selection.active;
  const folder = vscode.workspace.getWorkspaceFolder(editor.document.uri);
  const project = (folder || vscode.workspace.workspaceFolders?.[0])?.uri;
  if (!project || project.scheme !== "file") throw Error("请先打开当前文件所属项目。");
  const result = {project:project.fsPath, file:editor.document.uri.fsPath,
                  line:active.line + 1, column:active.character + 1};
  const ranges = editor.visibleRanges;
  if (ranges.length) result.visible = [ranges[0].start.line + 1, ranges.at(-1).end.line + 1];
  return result;
}

function defaultBinding() {
  const workspace = vscode.workspace.workspaceFile?.fsPath;
  const match = workspace && /^([a-f0-9]{32})-([a-f0-9]{32})\.code-workspace$/.exec(path.basename(workspace));
  const pairFile = process.env.ONECLICK_BRIDGE_FILE || path.join(process.env.LOCALAPPDATA || "", "OneClick", "bridge.json");
  const workspaceDir = path.join(path.dirname(pairFile), "workspaces");
  if (!match || path.resolve(path.dirname(workspace)).toLowerCase() !== path.resolve(workspaceDir).toLowerCase()) return null;
  return {task:match[1], resource:match[2]};
}

function activate(context) {
  let timer;
  let busy = false;
  let last = "";
  let seenCapture;
  const binding = () => {
    const chosen = context.workspaceState.get("oneclick.binding");
    return chosen === false ? null : (chosen || defaultBinding());
  };

  async function submit(mode, ticket, selected = binding()) {
    const payload = {source:"vscode", mode, state:snapshot()};
    if (selected) Object.assign(payload, selected);
    if (mode !== "preview" && !selected) throw Error("请先绑定当前工作区。");
    if (ticket) payload.ticket = ticket;
    await api("events", payload);
    return payload.state;
  }

  async function follow() {
    const selected = binding();
    if (!selected || busy) return;
    busy = true;
    try {
      const control = await api("control");
      const target = control.targets.find(item => item.type === "code" && item.task === selected.task &&
                                                   item.resource === selected.resource);
      if (!target) return;
      if (control.capture && control.capture !== seenCapture) {
        await submit("preview");
        seenCapture = control.capture;
      }
      const ticket = control.request?.task === selected.task ? control.request.ticket : null;
      if (!target.tracking && !ticket) return;
      const state = snapshot();
      const key = JSON.stringify([selected, state, ticket]);
      if (key === last) return;
      const event = {source:"vscode", mode:ticket ? "manual" : "auto", ...selected, state};
      if (ticket) event.ticket = ticket;
      await api("events", event);
      last = key;
    } catch { /* No writes or UI messages while disconnected. Manual commands report errors. */ }
    finally { busy = false; }
  }

  function changed() {
    clearTimeout(timer);
    if (binding()) timer = setTimeout(follow, 450);
  }

  function command(id, handler) {
    context.subscriptions.push(vscode.commands.registerCommand(id, async () => {
      try { return await handler(); }
      catch (error) { vscode.window.showWarningMessage(error.message); }
    }));
  }

  command("oneclick.previewEditor", async () => {
    const state = await submit("preview");
    vscode.window.showInformationMessage("编辑器状态已发送，请在 OneClick 里确认。");
    return state;
  });
  command("oneclick.saveEditor", async () => {
    const state = await submit("manual");
    vscode.window.showInformationMessage("当前源码断点已发送给 OneClick。");
    return state;
  });
  command("oneclick.bindEditor", async () => {
    snapshot();
    const control = await api("control");
    const entries = control.targets.filter(item => item.type === "code");
    if (!entries.length) throw Error("OneClick 中没有可绑定的 VS Code 任务资源。");
    const chosen = await vscode.window.showQuickPick(entries, {placeHolder:"选择对应的 OneClick 任务资源"});
    if (!chosen) return;
    const selected = {task:chosen.task, resource:chosen.resource};
    await submit("manual", null, selected);
    await context.workspaceState.update("oneclick.binding", selected);
    vscode.window.showInformationMessage("当前 VS Code 工作区已绑定。");
  });
  command("oneclick.unbindEditor", async () => {
    await context.workspaceState.update("oneclick.binding", false);
    vscode.window.showInformationMessage("已解除该工作区绑定。");
  });
  context.subscriptions.push(vscode.window.onDidChangeActiveTextEditor(changed),
    vscode.window.onDidChangeTextEditorSelection(changed),
    vscode.window.onDidChangeTextEditorVisibleRanges(changed));
  const status = setInterval(() => api("control").catch(() => {}), 29000);
  api("control").catch(() => {});
  const tick = setInterval(follow, 1800);
  context.subscriptions.push({dispose() { clearInterval(tick); clearInterval(status); clearTimeout(timer); }});
  return {snapshot};
}

module.exports = {activate};
