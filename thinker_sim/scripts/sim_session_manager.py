#!/usr/bin/env python3
"""Isaac Sim 容器内的场景会话管理器。

容器作为仿真宿主长期运行；场景由本进程动态拉起/停止。
对外暴露 127.0.0.1:8091 的极简 HTTP API：
  GET  /status
  POST /start   {"task": "UBTSim-..."}
  POST /stop
  GET  /logs?tail=200
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

PORT = int(os.environ.get("SIM_SESSION_PORT", "8091"))
LOG_DIR = Path(os.environ.get("SIM_SESSION_LOG_DIR", "/tmp/thinker-sim-sessions"))
STATE_FILE = LOG_DIR / "session.json"
START_SCRIPT = "/thinker_sim/scripts/start_sim.sh"

STATE: dict[str, Any] = {
    "running": False,
    "task": "",
    "pid": None,
    "started_at": None,
    "stopped_at": None,
    "log_file": "",
}


def _write_state() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(STATE, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_state() -> None:
    global STATE
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    if STATE_FILE.exists():
        try:
            parsed = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                STATE = {
                    "running": False,
                    "task": "",
                    "pid": None,
                    "started_at": None,
                    "stopped_at": STATE.get("stopped_at"),
                    "log_file": parsed.get("log_file", ""),
                }
        except (OSError, ValueError):
            pass


def _alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _stop_process() -> tuple[bool, str]:
    pid = STATE.get("pid")
    if not _alive(pid):
        STATE.update({"running": False, "task": "", "pid": None, "stopped_at": datetime.now().isoformat()})
        _write_state()
        return True, "场景进程已停止"

    try:
        os.killpg(int(pid), signal.SIGTERM)
    except OSError:
        try:
            os.kill(int(pid), signal.SIGTERM)
        except OSError:
            pass

    deadline = time.time() + 5
    while time.time() < deadline and _alive(pid):
        time.sleep(0.2)
    if _alive(pid):
        try:
            os.killpg(int(pid), signal.SIGKILL)
        except OSError:
            try:
                os.kill(int(pid), signal.SIGKILL)
            except OSError:
                pass

    _append_log(f"=== 场景停止: {STATE.get('task') or 'unknown'} ===")
    STATE.update({"running": False, "task": "", "pid": None, "stopped_at": datetime.now().isoformat()})
    _write_state()
    return True, "场景进程已停止"


def _start_scene(task: str) -> tuple[bool, str]:
    if not task:
        return False, "缺少 task"
    if STATE.get("running") and _alive(STATE.get("pid")):
        ok, message = _stop_process()
        if not ok:
            return False, message

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    safe_task = "".join(char if char.isalnum() or char in "-_" else "_" for char in task)
    log_file = LOG_DIR / f"{safe_task}-{int(time.time())}.log"
    env = os.environ.copy()
    env["UBT_SIM_TASK"] = task
    env["UBT_SIM_TRANSPORT"] = "rme"
    handle = log_file.open("a", encoding="utf-8")
    try:
        process = subprocess.Popen(
            ["/bin/bash", START_SCRIPT],
            cwd="/thinker_sim",
            env=env,
            stdout=handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    except OSError as exc:
        handle.close()
        return False, f"启动失败: {exc}"

    STATE.update({
        "running": True,
        "task": task,
        "pid": process.pid,
        "started_at": datetime.now().isoformat(),
        "stopped_at": None,
        "log_file": str(log_file),
    })
    _write_state()
    _append_log(f"=== 场景启动: {task} (pid={process.pid}) ===")
    return True, f"场景已启动: {task}"


def _logs(tail: int) -> str:
    log_file = STATE.get("log_file")
    if not log_file or not Path(log_file).exists():
        return ""
    lines = Path(log_file).read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[-tail:])


def _append_log(message: str) -> None:
    log_file = STATE.get("log_file")
    if not log_file:
        return
    try:
        Path(log_file).open("a", encoding="utf-8").write(f"[{datetime.now().isoformat(timespec='seconds')}] {message}\n")
    except OSError:
        pass


class Handler(BaseHTTPRequestHandler):
    def _json(self, payload: dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/status":
            if STATE.get("running") and not _alive(STATE.get("pid")):
                STATE.update({"running": False, "task": "", "pid": None, "stopped_at": datetime.now().isoformat()})
                _write_state()
            self._json(STATE)
            return
        if parsed.path == "/logs":
            tail = int(parse_qs(parsed.query).get("tail", ["200"])[0])
            self._json({"ok": True, "logs": _logs(tail)})
            return
        if parsed.path == "/health":
            self._json({"ok": True})
            return
        self._json({"ok": False, "detail": "not found"}, 404)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        payload: dict[str, Any] = {}
        length = int(self.headers.get("Content-Length", "0"))
        if length:
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                payload = {}
        if parsed.path == "/start":
            ok, message = _start_scene(str(payload.get("task") or ""))
            self._json({"ok": ok, "message": message, **STATE}, 200 if ok else 400)
            return
        if parsed.path == "/stop":
            ok, message = _stop_process()
            self._json({"ok": ok, "message": message, **STATE})
            return
        self._json({"ok": False, "detail": "not found"}, 404)

    def log_message(self, fmt: str, *args: Any) -> None:
        print("[sim-session] " + fmt % args, flush=True)


def main() -> None:
    _load_state()
    _write_state()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"[sim-session] listening on 127.0.0.1:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
