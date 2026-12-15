"""数据转换任务服务（契约 §5.2 / T-003）。

把 `convert.sh`（HDF5 → LeRobot v3）包装成任务：
- 在 train 容器内执行（裸 `python`，容器 PATH 自带 h5py；**不是** venv 解释器）
- `SRC_ROOT` 总是显式传（默认 `/thinker_sim/dataset/tienkung_dex`），不依赖脚本回退
- `TGT_PATH` 固定 `/thinker_il/dataset`（`/thinker_sim` 在 train 容器内是只读挂载）
"""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime
from typing import Any, Awaitable, Callable
from uuid import uuid4

from thinker_view.backend.config import settings
from thinker_view.backend.schemas import ConvertRequest, TaskArtifacts, TaskInfo

Publisher = Callable[[str, dict[str, Any]], Awaitable[None]]

CONVERT_SH = "/thinker_il/scripts/convert/tienkung_dex/convert.sh"
CONFIG_DIR = "/thinker_il/scripts/convert/tienkung_dex/configs"
TGT_PATH = "/thinker_il/dataset"

# 前置校验在容器内一次跑完：容器内的路径与宿主机不同，判断只能进容器做
_PREFLIGHT = r'''
src="$1"; repo="$2"; tgt="$3"
[ -d "$src" ] || { echo "NOSRC"; exit 0; }
find "$src" -maxdepth 3 -name trajectory.hdf5 -print -quit 2>/dev/null | grep -q . || { echo "NOH5"; exit 0; }
if [ -e "$tgt/$repo" ]; then echo "EXISTS"; else echo "OK"; fi
'''


class ConvertService:
    def __init__(self) -> None:
        self._tasks: dict[str, TaskInfo] = {}
        self._processes: dict[str, asyncio.subprocess.Process] = {}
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
    @staticmethod
    def resolve_src_root(request: ConvertRequest) -> str:
        if request.src_root:
            return request.src_root
        return str(settings.sim_dataset_dir / "tienkung_dex")

    @staticmethod
    def resolve_config(request: ConvertRequest) -> str | None:
        if not request.config:
            return None
        if "/" in request.config:
            return request.config
        return f"{CONFIG_DIR}/{request.config}"

    async def _docker(self, args: list[str]) -> tuple[int, str]:
        process = await asyncio.create_subprocess_exec(
            "docker", "exec", settings.train_container, *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        out, _ = await process.communicate()
        return process.returncode or 0, (out.decode("utf-8", "replace") if out else "").strip()

    def build_argv(self, request: ConvertRequest, src_root: str, config: str | None) -> list[str]:
        argv = [
            "docker", "exec", "-i",
            "-e", f"SRC_ROOT={src_root}",
            "-e", f"TGT_PATH={TGT_PATH}",
            "-e", f"REPO_ID={request.repo_id}",
            "-e", f"FPS={request.fps}",
        ]
        if config:
            argv += ["-e", f"CONFIG={config}"]
        argv += [settings.train_container, "bash", CONVERT_SH]
        if request.overwrite:
            argv.append("--overwrite")
        if request.save_one:
            argv += ["--save_one", "true"]
        return argv

    async def start(self, request: ConvertRequest) -> tuple[TaskInfo | None, str | None]:
        if request.fps <= 0:
            return None, "fps 必须为正数"

        src_root = self.resolve_src_root(request)
        config = self.resolve_config(request)

        code, out = await self._docker(["bash", "-c", _PREFLIGHT, "bash", src_root, request.repo_id, TGT_PATH])
        if code != 0:
            return None, f"前置检查失败（容器 {settings.train_container} 不可用？）: {out[:200]}"
        marker = out.strip().splitlines()[-1] if out.strip() else ""
        if marker == "NOSRC":
            return None, f"源数据目录不存在或为空: {src_root}"
        if marker == "NOH5":
            return None, f"源目录下未找到 trajectory.hdf5: {src_root}"
        if marker == "EXISTS" and not request.overwrite:
            return None, f"数据集已存在: {request.repo_id}，如需覆盖请设置 overwrite"

        if config:
            exists_code, _ = await self._docker(["test", "-f", config])
            if exists_code != 0:
                return None, f"配置文件不存在: {config}"

        argv = self.build_argv(request, src_root, config)
        try:
            process = await asyncio.create_subprocess_exec(
                *argv,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except OSError as exc:
            return None, f"转换进程启动失败: {exc}"

        task_id = uuid4().hex[:10]
        now = datetime.now()
        task = TaskInfo(
            task_id=task_id,
            kind="convert",
            state="running",
            stage="启动转换",
            progress=-1.0,  # 转换器无进度行输出，契约 §4 允许 -1 表示不可估算
            created_at=now,
            updated_at=now,
            params=request.model_dump(),
            artifacts=TaskArtifacts(
                output_dir=f"{TGT_PATH}/{request.repo_id}",
                dataset=request.repo_id,
            ),
        )
        self._tasks[task_id] = task
        self._processes[task_id] = process
        self._logs[task_id] = deque(maxlen=settings.log_queue_size)

        asyncio.create_task(self._pump(task_id, process))
        await self._emit(task_id, {"type": "job", "state": "running", "stage": task.stage})
        return task, None

    # ---------------------------------------------------------------- 运行
    async def _pump(self, task_id: str, process: asyncio.subprocess.Process) -> None:
        task = self._tasks[task_id]
        if process.stdout is not None:
            async for raw in process.stdout:
                line = (raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw).rstrip()
                self._logs[task_id].append(line)
                text = line.strip()
                if text:
                    task.stage = text[:120]
                    task.updated_at = datetime.now()
                await self._emit(task_id, {"type": "log", "line": line})

        code = await process.wait()
        task.state = "succeeded" if code == 0 else "failed"
        task.stage = "转换完成" if code == 0 else f"转换失败（退出码 {code}）"
        if code != 0:
            tail = " | ".join(list(self._logs[task_id])[-3:])
            task.error = f"转换进程退出码 {code}" + (f"：{tail[:200]}" if tail else "")
        task.progress = 1.0 if code == 0 else -1.0
        task.updated_at = datetime.now()
        await self._emit(
            task_id,
            {"type": "job", "state": task.state, "stage": task.stage, "error": task.error},
        )

    async def stop(self, task_id: str) -> bool:
        process = self._processes.get(task_id)
        task = self._tasks.get(task_id)
        if process is None or task is None or process.returncode is not None:
            return False
        process.terminate()
        task.state = "stopped"
        task.stage = "已停止"
        task.updated_at = datetime.now()
        await self._emit(task_id, {"type": "job", "state": "stopped", "stage": task.stage})
        return True

    async def _emit(self, task_id: str, payload: dict[str, Any]) -> None:
        if self._publisher is None:
            return
        await self._publisher(f"tasks.{task_id}", {"task_id": task_id, "kind": "convert", **payload})


convert_service = ConvertService()
