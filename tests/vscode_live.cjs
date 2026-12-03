// Runs inside the actual VS Code extension host, never against a user project.
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const vscode = require("vscode");

const delay = ms => new Promise(resolve => setTimeout(resolve, ms));

async function run() {
  const expected = JSON.parse(process.env.ONECLICK_QA_EXPECTED);
  const extension = vscode.extensions.getExtension("oneclick-local.oneclick-breakpoints");
  assert(extension, "Extension was not loaded.");
  const api = await extension.activate();
  let current;
  for (let attempt = 0; attempt < 40; attempt++) {
    try { current = api.snapshot(); } catch {}
    if (current && path.basename(current.file) === expected.file && current.line === expected.line &&
        current.column === expected.column) break;
    await delay(200);
  }
  assert(current, "No active editor.");
  const clean = state => ({file:path.basename(state.file), line:state.line, column:state.column});
  assert.deepEqual(clean(current), {file:expected.file, line:expected.line, column:expected.column});
  const proof = {opened:clean(current), activeWorkspace:Boolean(vscode.workspace.workspaceFile),
                 vscode:vscode.version};
  if (expected.advance) {
    const other = vscode.Uri.joinPath(vscode.workspace.workspaceFolders[0].uri, "sample_b.py");
    const editor = await vscode.window.showTextDocument(await vscode.workspace.openTextDocument(other));
    editor.selection = new vscode.Selection(6, 8, 6, 8);
    const manual = await vscode.commands.executeCommand("oneclick.saveEditor");
    proof.manuallySaved = clean(manual);
    assert.deepEqual(proof.manuallySaved, {file:"sample_b.py", line:7, column:9});
    editor.selection = new vscode.Selection(7, 11, 7, 11);
    await delay(2800);
    proof.automaticPosition = clean(api.snapshot());
  }
  await fs.writeFile(process.env.ONECLICK_QA_RESULT, JSON.stringify(proof, null, 2));
  if (expected.switchCheck) {
    const flag = process.env.ONECLICK_QA_RESULT + ".resume";
    let ready = false;
    for (let attempt = 0; attempt < 150; attempt++) {
      try { await fs.access(flag); ready = true; break; } catch {}
      await delay(200);
    }
    assert(ready, "Desktop switch did not return to VS Code.");
    proof.actualEditorAfterSwitch = clean(api.snapshot());
    assert.deepEqual(proof.actualEditorAfterSwitch, {file:"sample_b.py", line:8, column:12});
    await fs.writeFile(process.env.ONECLICK_QA_RESULT + ".returned", JSON.stringify(proof, null, 2));
  }
}
exports.run = run;
