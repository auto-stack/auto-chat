"""ACE acceptance tests for `auto-chat` (`D:/autostack/auto-chat`).

Exercises the real `auto-ui-tool --internal-vm-exec-ace` package lane
(merged in-process backend, zero TCP):
- isolated `CHAT_DATA_DIR` cold boot + `DoRegister` interaction (`1:click:0:3`),
  verifying `engine == "package"`, rendered frames >= 3, `booted == True`,
  `st_online == True`, `st_login_error == "请输入名字"`, and zero
  `back-proxy` / `VM_SESSION_FATAL` errors
- negative `AUTO_UI_ENGINE=vm` refusal
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_ENTRY = REPO_ROOT / "src" / "front" / "app.at"
DEFAULT_TOOL = pathlib.Path(
    r"D:\autostack\plan-artifacts\plan-064\auto-os\build\debug\auto-ui-tool.exe"
)


def resolve_tool_bin() -> pathlib.Path:
    env_bin = os.environ.get("AUTO_UI_ACE_BIN") or os.environ.get("AUTO_UI_TOOL_BIN")
    if env_bin:
        p = pathlib.Path(env_bin)
        if not p.is_file():
            raise FileNotFoundError(f"AUTO_UI_TOOL_BIN not found: {p}")
        return p
    if DEFAULT_TOOL.is_file():
        return DEFAULT_TOOL
    raise FileNotFoundError(
        f"auto-ui-tool.exe not found at {DEFAULT_TOOL}; set AUTO_UI_TOOL_BIN"
    )


def package_states(ev: dict, instance: int = 0) -> dict:
    sessions = ev.get("sessions") or []
    if not sessions:
        raise AssertionError("evidence missing sessions")
    st = sessions[0].get("package_states") or sessions[0].get("states") or []
    if instance >= len(st):
        raise AssertionError(f"missing states[{instance}] (len={len(st)})")
    return dict(st[instance])


def run_ace_chat(
    data_dir: pathlib.Path,
    *,
    engine: str = "ace",
    script: str = "",
    hold_ms: int = 8000,
    min_frames: int = 3,
) -> tuple[subprocess.CompletedProcess[str], dict | None]:
    tool = resolve_tool_bin()
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
        ev_path = pathlib.Path(tf.name)
    try:
        env = os.environ.copy()
        env["CHAT_DATA_DIR"] = str(data_dir)
        env["AUTO_UI_ENGINE"] = engine
        env["AUTO_UI_HOLD_MS"] = str(hold_ms)
        env["AUTO_UI_MIN_FRAMES"] = str(min_frames)
        env["AUTO_UI_EVIDENCE_PATH"] = str(ev_path)
        if script:
            env["AUTO_UI_SCRIPT"] = script
        else:
            env.pop("AUTO_UI_SCRIPT", None)

        proc = subprocess.run(
            [str(tool), "--internal-vm-exec-ace", str(APP_ENTRY)],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
        )
        ev = None
        if ev_path.is_file() and ev_path.stat().st_size > 0:
            ev = json.loads(ev_path.read_text(encoding="utf-8"))
        return proc, ev
    finally:
        ev_path.unlink(missing_ok=True)


class AutoChatAceAcceptanceTest(unittest.TestCase):
    def test_ace_boot_and_register_validation_interaction(self) -> None:
        with tempfile.TemporaryDirectory(prefix="auto_chat_ace_") as tmp:
            data_dir = pathlib.Path(tmp) / "data"
            data_dir.mkdir(parents=True, exist_ok=True)
            proc, ev = run_ace_chat(data_dir, script="1:click:0:3")
            combined = proc.stdout + "\n" + proc.stderr
            self.assertEqual(
                proc.returncode,
                0,
                f"ACE run failed (rc={proc.returncode}):\n{combined}",
            )
            self.assertNotIn("VM_SESSION_FATAL", combined)
            self.assertNotIn("session failed to load", combined)
            self.assertIsNotNone(ev, "expected evidence JSON")
            assert ev is not None
            self.assertEqual(ev.get("engine"), "package")
            self.assertGreaterEqual(int(ev.get("frames_rendered") or 0), 3)
            self.assertEqual(ev.get("errors"), [])

            states = package_states(ev)
            self.assertIs(states.get("booted"), True)
            self.assertIs(states.get("st_online"), True)
            self.assertEqual(states.get("st_login_error"), "请输入名字")

    def test_vm_engine_refused_by_ace_lane(self) -> None:
        with tempfile.TemporaryDirectory(prefix="auto_chat_vm_refusal_") as tmp:
            data_dir = pathlib.Path(tmp) / "data"
            data_dir.mkdir(parents=True, exist_ok=True)
            proc, _ = run_ace_chat(data_dir, engine="vm", hold_ms=1000, min_frames=1)
            self.assertNotEqual(
                proc.returncode,
                0,
                "AUTO_UI_ENGINE=vm must be refused on --internal-vm-exec-ace",
            )


if __name__ == "__main__":
    unittest.main()
