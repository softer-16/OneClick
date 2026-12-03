"""End-to-end VS Code on Windows, with private state and extension profiles isolated."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch
from threading import Event

from PySide6.QtWidgets import QApplication, QWidget

from oneclick import launch, windows
from oneclick.bridge import Bridge
from oneclick.progress import Progress
from oneclick.storage import ROOT, Store, atomic_json, scene
from tests.windows_smoke import TestPages


def run(output, switch_check=False):
    app = QApplication([])
    parent = QWidget()
    executable = windows.code_executable()
    assert executable
    with TemporaryDirectory(prefix="OneClick-editor-QA-", ignore_cleanup_errors=True) as home:
        root = Path(home)
        data = root / "data"
        output.mkdir(parents=True, exist_ok=True)
        bridge = Bridge(data, 0)
        progress = None
        try:
            store = Store(data)
            task = store.tasks[1]
            task["resources"] = task["resources"][:1]
            task["devices"]["windows"]["tracking"] = True
            task["devices"]["windows"]["layout"] = "none"
            store.save(tasks=[task])
            progress = Progress(store, bridge, parent)
            progress.used(task["id"])
            results = []
            for index, expected in enumerate((
                {"file": "sample.py", "line": 5, "column": 9, "advance": True},
                {"file": "sample_b.py", "line": 8, "column": 12, "advance": False},
            )):
                expected["switchCheck"] = switch_check and index == 0
                result_path = root / f"proof-{index}.json"
                user_dir = root / f"code-profile-{index}"
                logs = root / f"editor-test-{index}.log"
                processes = []

                def spawn(exe, *args):
                    assert exe == executable
                    env = os.environ.copy()
                    env.pop("ELECTRON_RUN_AS_NODE", None)
                    env["ONECLICK_BRIDGE_FILE"] = str(data / "bridge.json")
                    env["ONECLICK_QA_RESULT"] = str(result_path)
                    env["ONECLICK_QA_EXPECTED"] = json.dumps(expected)
                    command = [str(exe), *map(str, args), f"--user-data-dir={user_dir}",
                               f"--extensions-dir={root / 'extensions'}", "--skip-welcome", "--skip-release-notes",
                               "--disable-workspace-trust",
                               f"--extensionDevelopmentPath={ROOT / 'extensions' / 'vscode'}",
                               f"--extensionTestsPath={ROOT / 'tests' / 'vscode_live.cjs'}"]
                    with logs.open("wb") as stream:
                        processes.append(subprocess.Popen(command, env=env, stdout=stream, stderr=stream))

                # Requests still enter the production launch path, with only the isolated
                # test runner's flags supplied to the real VS Code executable.
                with patch.object(launch, "spawn", spawn):
                    resources = launch.run_task(store.tasks[0], data, None, Event())
                assert resources[0].requested
                until = monotonic() + 30
                while not result_path.exists() and monotonic() < until:
                    progress.tick()
                    app.processEvents()
                    sleep(0.1)
                if not result_path.exists():
                    tail = logs.read_text(errors="replace").splitlines()[-14:] if logs.exists() else []
                    print("Isolated VS Code logs:", "\n".join(tail))
                    raise RuntimeError("VS Code did not produce a position proof.")
                proof = json.loads(result_path.read_bytes())
                if expected["switchCheck"]:
                    assert resources[0].claim, "VS Code window identity could not be established"
                    progress.remember(task["id"], resources)
                    progress.tick()
                    progress.flush()
                    pages = TestPages()
                    try:
                        other = scene({"name":"隔离网页任务 · QA", "resources":[
                            {"type":"web", "url":pages.url("problem")},
                        ]})
                        store.save(tasks=[*store.tasks, other])
                        progress.publish()
                        progress.used(other["id"])
                        launched_other = launch.run_task(other, data, None, Event(), browser_preference="chrome")
                        assert launched_other[0].requested
                        progress.used(task["id"])
                        restored = launch.run_task(progress.task(task["id"]), data, None, Event(),
                                                   remembered=progress.claims[task["id"]])[0]
                        assert restored.reused and not restored.requested
                        result_path.with_suffix(".json.resume").touch()
                        for process in processes:
                            process.wait(timeout=12)
                        proof = json.loads(result_path.with_suffix(".json.returned").read_bytes())
                        proof["desktopReusedVerifiedWindow"] = True
                        proof["editorWindowWasForeground"] = restored.foreground
                    finally:
                        pages.close()
                for process in processes:
                    process.wait(timeout=20)
                    assert process.returncode == 0, "VS Code integration test process did not exit cleanly."
                progress.tick()
                progress.flush()
                store = Store(data)
                progress.store = store
                state = store.tasks[0]["checkpoint"]["resources"][task["resources"][0]["id"]]
                proof["checkpointAfterReopen"] = {
                    "file": Path(state["file"]).name, "line": state["line"], "column": state["column"],
                }
                assert proof["checkpointAfterReopen"] == {"file": "sample_b.py", "line": 8, "column": 12}
                assert store.tasks[0]["resources"][0]["file"] == "sample.py"
                results.append(proof)
                print(json.dumps(proof, ensure_ascii=False), flush=True)
            atomic_json(output / "vscode-live.json", {"phases": results})
        finally:
            if progress:
                progress.close()
            bridge.close()


if __name__ == "__main__":
    run(Path(sys.argv[1]), "--switch-check" in sys.argv[2:])
