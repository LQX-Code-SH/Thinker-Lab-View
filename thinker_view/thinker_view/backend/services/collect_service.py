"""仿真采集任务服务（契约 §5.1 / §5.1.1 / §6 / §8）。

把 `save_data.sh --batch N` 包装成可查询、可停止、可推送进度的任务：
- 子进程在 `thinker-sim` 容器内执行（需 ROS2 与 `/sim/cmd_reset`）；
- **强制注入** `ROS_DOMAIN_ID=<settings.sim_ros_domain_id>`（P0：禁止与真机同域）；
- 固定 `LC_ALL/LANG=C.UTF-8`、`PYTHONUNBUFFERED=1`（否则中文进度行可能被转义）；
- 逐行解析 stdout 更新 `counters/stage`，并推到 WS `tasks.<task_id>`。
"""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime
from typing import Any, Awaitable, Callable
from uuid import uuid4

from thinker_view.backend.config import settings
from thinker_view.backend.schemas import (
    CollectRequest,
    TaskArtifacts,
    TaskCounters,
    TaskInfo,
)
from thinker_view.backend.services.collect_progress import CollectProgress, apply_line
from thinker_view.backend.services.simulation_service import SCENE_BY_TASK, simulation_service

Publisher = Callable[[str, dict[str, Any]], Awaitable[None]]

SAVE_DATA = "/thinker_sim/teleoperation/control/tienkung_dex/save_data.sh"
DEFAULT_OUTPUT = "/thinker_sim/dataset/tienkung_dex"
MIN_EPISODES = 1
MAX_EPISODES = 200


class CollectService:
    def __init__(self) -> None:
        self._tasks: dict[str, TaskInfo] = {}
        self._processes: dict[str, asyncio.subprocess.Process] = {}
        self._progress: dict[str, CollectProgress] = {}
        self._logs: dict[str, deque[str]] = {}
        self._publisher: Publisher | None = None

    def set_publisher(self, publisher: Publisher | None) -> None:
        self._publisher = publisher

    # ---------------------------------------------------------------- 查询
    def get(self, task_id: str) -> TaskInfo | None:
        return self._tasks.get(task_id)

    def list(self) -> list[TaskInfo]:
        return sorted(self._tasks.values(), key=lambda item: item.created_at, reverse=True)

    def logs(self, task_id: str, limit: int = 200) -> list[str]:
        return list(self._logs.get(task_id, ()))[-limit:]

    # ---------------------------------------------------------------- 启动
    def build_argv(self, request: CollectRequest) -> list[str]:
        """构造 `docker exec` 命令。环境变量用 `-e` 传，不依赖容器内 `env` 命令。"""
        argv = [
            "docker", "exec", "-i",
            "-e", f"ROS_DOMAIN_ID={settings.sim_ros_domain_id}",
            "-e", "LC_ALL=C.UTF-8",
            "-e", "LANG=C.UTF-8",
            "-e", "PYTHONUNBUFFERED=1",
        ]
        output_dir = request.output_dir or str(settings.sim_dataset_dir / "tienkung_dex")
        argv += ["-e", f"UBT_SIM_DEX_OUTPUT_DIR={output_dir}"]
        argv += [settings.sim_container, "bash", SAVE_DATA, "--batch", str(request.episodes)]
        if request.variant == "brainco":
            argv += ["--variant", "brainco"]
        if request.randomize_apple:
            argv += ["--randomize-apple"]
        return argv

    async def start(self, request: CollectRequest) -> tuple[TaskInfo | None, str | None]:
        """返回 (task, error_detail)。参数与前置条件不满足时 task 为 None。"""
        if not MIN_EPISODES <= request.episodes <= MAX_EPISODES:
            return None, f"集数须在 {MIN_EPISODES}~{MAX_EPISODES} 之间"
        if request.task not in SCENE_BY_TASK:
            return None, f"未知仿真场景: {request.task}"

        status = await simulation_service.status()
        if not status.scene_running:
            return None, "仿真场景未运行，请先启动场景"
        # 契约 §5.1.1：域未隔离时拒绝采集，避免指令下发到真机同域。
        if not status.domain_isolated:
            return None, (
                f"仿真域隔离未生效（当前 {status.ros_domain_id}，"
                f"要求 {status.expected_ros_domain_id}），拒绝采集；"
                "请先调用 POST /simulation/container/recreate"
            )

        argv = self.build_argv(request)
        try:
            process = await asyncio.create_subprocess_exec(
                *argv,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except OSError as exc:
            return None, f"采集进程启动失败: {exc}"

        task_id = uuid4().hex[:10]
        now = datetime.now()
        progress = CollectProgress(total=request.episodes)
        task = TaskInfo(
            task_id=task_id,
            kind="collect",
            state="running",
            stage="启动采集",
            progress=0.0,
            created_at=now,
            updated_at=now,
            params=request.model_dump(),
            artifacts=TaskArtifacts(output_dir=request.output_dir or str(settings.sim_dataset_dir / "tienkung_dex")),
            counters=TaskCounters(done=0, total=request.episodes, failed=0),
        )
        self._tasks[task_id] = task
        self._processes[task_id] = process
        self._progress[task_id] = progress
        self._logs[task_id] = deque(maxlen=settings.log_queue_size)

        asyncio.create_task(self._pump(task_id, process))
        await self._emit(task_id, {"type": "job", "state": "running", "stage": task.stage})
        return task, None

    # ---------------------------------------------------------------- 运行
    async def _pump(self, task_id: str, process: asyncio.subprocess.Process) -> None:
        task = self._tasks[task_id]
        progress = self._progress[task_id]
        if process.stdout is not None:
            async for raw in process.stdout:
                line = (raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw).rstrip()
                self._logs[task_id].append(line)
                apply_line(progress, line)
                task.stage = progress.stage or task.stage
                task.progress = progress.progress
                task.counters = TaskCounters(**progress.as_counters())
                task.updated_at = datetime.now()
                await self._emit(task_id, {"type": "log", "line": line})
                await self._emit(
                    task_id,
                    {
                        "type": "progress",
                        "progress": task.progress,
                        "counters": task.counters.model_dump(),
                        "stage": task.stage,
                    },
                )

        code = await process.wait()
        ok = code == 0
        # 契约 §8：至少一集成功即 succeeded；全失败才 failed（与脚本退出码一致）。
        progress.finish(ok=ok)
        task.counters = TaskCounters(**progress.as_counters())
        task.progress = 1.0 if ok else progress.progress
        task.state = "succeeded" if ok else "failed"
        task.stage = progress.stage or ("采集完成" if ok else "采集失败")
        if not ok:
            task.error = f"采集进程退出码 {code}" + (
                "（连续失败熔断，疑似桥接/仿真未就绪）" if progress.failed else ""
            )
        if progress.parse_warned:
            task.error = (task.error + "；" if task.error else "") + "日志格式异常，进度为估算值"
        task.updated_at = datetime.now()
        await self._emit(
            task_id,
            {"type": "job", "state": task.state, "stage": task.stage, "error": task.error},
        )

    async def _kill_in_container(self) -> bool:
        """在容器内终止采集脚本并确认进程消失（DEF-M1-001）。

        `docker exec` 客户端进程被 terminate 不会带走容器内的 bash/pick_apple（会成孤儿
        继续跑，实测 stop 后仍产出新目录），所以必须在容器内显式 kill。
        模式用 `[s]ave_data.sh` 形式，避免 pkill 匹配到执行它的 bash 自身。
        """
        script = (
            'pkill -f "[s]ave_data.sh" 2>/dev/null; '
            'pkill -f "[p]ick_apple.py" 2>/dev/null; '
            'sleep 0.8; '
            # pick_apple.py 不响应 SIGTERM（实测停止后残留），补 SIGKILL
            'pkill -9 -f "[s]ave_data.sh" 2>/dev/null; '
            'pkill -9 -f "[p]ick_apple.py" 2>/dev/null; '
            'sleep 0.5; '
            'pgrep -f "[s]ave_data.sh|[p]ick_apple.py" >/dev/null && exit 1 || exit 0'
        )
        proc = await asyncio.create_subprocess_exec(
            "docker", "exec", settings.sim_container, "bash", "-c", script,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await proc.communicate()
        return (proc.returncode or 0) == 0

    async def stop(self, task_id: str) -> bool:
        process = self._processes.get(task_id)
        task = self._tasks.get(task_id)
        if process is None or task is None or process.returncode is not None:
            return False
        process.terminate()
        # 测试判据：stop 返回后 5s 内 pgrep save_data.sh/pick_apple.py 均为 0
        for _ in range(10):
            if await self._kill_in_container():
                break
            await asyncio.sleep(0.5)
        task.state = "stopped"
        task.stage = "已停止"
        task.updated_at = datetime.now()
        await self._emit(task_id, {"type": "job", "state": "stopped", "stage": task.stage})
        return True

    async def _emit(self, task_id: str, payload: dict[str, Any]) -> None:
        if self._publisher is None:
            return
        await self._publisher(f"tasks.{task_id}", {"task_id": task_id, "kind": "collect", **payload})


collect_service = CollectService()
