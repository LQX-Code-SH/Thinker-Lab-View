"""评估任务服务（契约 §5.3 / T-007）。

把 eval_policy.py 包装成可查询、可停止、可推送进度的异步任务：
- 一律 docker exec -i <train_container>，解释器 settings.train_python（不假设后端容器有 venv）；
- 入参只收 model/checkpoint/dataset，后端拼容器内绝对路径，防越权；
- 产物落 /thinker_il/output/eval/<task_id>/results.json 与 .../plots；
- 运行期失败取 stderr 首条 [ERROR]，无 ERROR 时兜底末行或 stderr 关键词（算法 §6 #3/#4）。
"""

from __future__ import annotations

import asyncio
import json
import re
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable
from uuid import uuid4

from thinker_view.backend.config import settings
from thinker_view.backend.schemas import (
    EvalPlot,
    EvalRequest,
    EvalResult,
    EvalSummary,
    TaskArtifacts,
    TaskInfo,
)
from thinker_view.backend.services.job_registry import job_registry

Publisher = Callable[[str, dict[str, Any]], Awaitable[None]]

EVAL_SCRIPT = "/thinker_il/scripts/eval/eval_policy.py"
PLOT_RE = re.compile(r"^episode_\d{4,}\.png$")
SKIPPED_RE = re.compile(r"Episode\s+\d+\s+SKIPPED")
NO_VALID = "No episodes were successfully evaluated"

# 前置校验在容器内一次跑完（容器路径与宿主机可能不同）
# 占位符顺序：policy_dir, dataset_meta, output_parent
_PREFLIGHT = r'''
policy="$1"; meta="$2"; out="$3"
[ -f "$policy/config.json" ] || { echo "NO_CONFIG"; exit 0; }
[ -f "$policy/model.safetensors" ] || { echo "NO_WEIGHTS"; exit 0; }
[ -f "$meta" ] || { echo "NO_DATASET"; exit 0; }
[ -d "$out" ] && [ -w "$out" ] || { echo "NO_WRITABLE"; exit 0; }
echo "OK"
'''


class EvalService:
    def __init__(self) -> None:
        self._tasks: dict[str, TaskInfo] = {}
        self._processes: dict[str, asyncio.subprocess.Process] = {}
        self._logs: dict[str, deque[str]] = {}
        self._results: dict[str, EvalResult] = {}
        self._plots: dict[str, list[EvalPlot]] = {}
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

    # ---------------------------------------------------------------- 路径
    @staticmethod
    def policy_dir(request: EvalRequest) -> str:
        return f"/thinker_il/model/{request.model}/checkpoints/{request.checkpoint}/pretrained_model"

    @staticmethod
    def dataset_meta(request: EvalRequest) -> str:
        return f"/thinker_il/dataset/{request.dataset}/meta/info.json"

    def _task_paths(self, task_id: str) -> tuple[str, str, str]:
        base = f"{settings.output_dir}/eval/{task_id}"
        return f"{base}/results.json", f"{base}/plots", base

    def _host_task_base(self, task_id: str) -> Path:
        """宿主机可读的任务目录：容器用 settings.output_dir，宿主机直跑按 data_dir 父级推导（同 training.py）。"""
        container_base = Path(settings.output_dir) / "eval" / task_id
        if container_base.exists():
            return container_base
        return settings.data_dir.parent / "output" / "eval" / task_id

    async def _docker(self, args: list[str]) -> tuple[int, str]:
        process = await asyncio.create_subprocess_exec(
            "docker", "exec", settings.train_container, *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        out, _ = await process.communicate()
        return process.returncode or 0, (out.decode("utf-8", "replace") if out else "").strip()

    # ---------------------------------------------------------------- 校验 + 启动
    async def start(self, request: EvalRequest) -> tuple[TaskInfo | None, str | None, int]:
        # 参数校验（算法 §6 #2/#3/#7）
        if request.episodes is not None and request.episodes < 1:
            return None, "episodes 必须 >= 1", 422
        if request.inference_freq < 1:
            return None, "inference_freq 必须 >= 1", 422
        if request.max_steps is not None and request.max_steps < 1:
            return None, "max_steps 必须 >= 1", 422
        if request.start_episode < 0:
            return None, "start_episode 必须 >= 0", 422
        if any(sep in value for value in (request.model, request.checkpoint, request.dataset) for sep in ("/", "\\", "..")):
            return None, "model/checkpoint/dataset 不能包含路径分隔符", 422

        # GPU 争用（契约 §5.3：有 running 训练任务 → 409）
        for job in job_registry.list():
            if job.state == "running":
                return None, "训练任务正在占用 GPU，请等待完成后再评估", 409

        task_id = uuid4().hex[:10]
        results_path, plot_dir, base = self._task_paths(task_id)
        policy = self.policy_dir(request)
        meta = self.dataset_meta(request)

        # 容器内前置校验
        code, out = await self._docker(
            ["bash", "-c", _PREFLIGHT, "bash", policy, meta, base]
        )
        if code != 0:
            return None, f"前置检查失败（容器 {settings.train_container} 不可用？）: {out[:200]}", 409
        marker = out.strip().splitlines()[-1] if out.strip() else ""
        if marker == "NO_CONFIG":
            return None, f"checkpoint 不存在或不完整: {policy}", 404
        if marker == "NO_WEIGHTS":
            return None, f"checkpoint 缺少权重文件: {policy}", 404
        if marker == "NO_DATASET":
            return None, f"数据集不存在: {request.dataset}", 404
        if marker == "NO_WRITABLE":
            return None, f"输出目录不可写: {base}", 500

        argv = self.build_argv(request, task_id, policy, results_path, plot_dir)
        try:
            process = await asyncio.create_subprocess_exec(
                *argv,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except OSError as exc:
            return None, f"评估进程启动失败: {exc}", 409

        now = datetime.now()
        task = TaskInfo(
            task_id=task_id,
            kind="eval",
            state="running",
            stage="启动评估",
            progress=-1.0,
            created_at=now,
            updated_at=now,
            params=request.model_dump(),
            artifacts=TaskArtifacts(output_dir=base, results_path=results_path),
        )
        self._tasks[task_id] = task
        self._processes[task_id] = process
        self._logs[task_id] = deque(maxlen=settings.log_queue_size)
        asyncio.create_task(self._pump(task_id, request, results_path, plot_dir, process))
        await self._emit(task_id, {"type": "job", "state": "running", "stage": task.stage})
        return task, None, 200

    def build_argv(
        self, request: EvalRequest, task_id: str, policy: str, results_path: str, plot_dir: str
    ) -> list[str]:
        """构造容器内 eval_policy.py 命令（复用训练容器前缀）。"""
        argv = [
            settings.train_python, EVAL_SCRIPT,
            "--policy-path", policy,
            "--dataset-path", f"/thinker_il/dataset/{request.dataset}",
            "--output", results_path,
            "--plot-dir", plot_dir,
            "--inference-freq", str(request.inference_freq),
            "--device", request.device,
            "--seed", str(request.seed),
        ]
        if request.episodes is not None:
            argv += ["--episodes", str(request.episodes)]
        if request.start_episode:
            argv += ["--start-episode", str(request.start_episode)]
        if request.max_steps is not None:
            argv += ["--max-steps", str(request.max_steps)]
        if request.plot:
            argv += ["--plot"]
        # 不传 --save-predictions：逐帧曲线 M1 不做（契约 §5.3）
        return ["docker", "exec", "-i", settings.train_container, *argv]

    # ---------------------------------------------------------------- 运行
    async def _pump(
        self,
        task_id: str,
        request: EvalRequest,
        results_path: str,
        plot_dir: str,
        process: asyncio.subprocess.Process,
    ) -> None:
        task = self._tasks[task_id]
        stderr_lines: list[str] = []
        skipped = 0
        if process.stdout is not None:
            async for raw in process.stdout:
                line = (raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw).rstrip()
                self._logs[task_id].append(line)
                text = line.strip()
                if SKIPPED_RE.search(text):
                    skipped += 1
                if text.startswith("[ERROR]") or NO_VALID in text:
                    stderr_lines.append(text)
                if text:
                    task.stage = text[:120]
                    task.updated_at = datetime.now()
                await self._emit(task_id, {"type": "log", "line": line})

        code = await process.wait()
        ok = code == 0
        task.state = "succeeded" if ok else "failed"
        task.stage = "评估完成" if ok else "评估失败"
        task.progress = 1.0 if ok else 0.0

        if ok:
            result = self._build_result(task_id, request, results_path, plot_dir, skipped)
            if result is not None:
                self._results[task_id] = result
            else:
                # 结果 JSON 缺失/损坏 → 失败
                task.state = "failed"
                task.progress = 0.0
                task.error = "评估结果文件缺失或无法解析"
        else:
            # 失败映射：优先 [ERROR] 首行；OOM/全失败原因保留（算法 §6 #3/#4）
            if any(NO_VALID in line for line in stderr_lines) or any(NO_VALID in line for line in self._logs[task_id]):
                task.error = "所有 episode 均失败或无有效帧"
            elif stderr_lines:
                task.error = stderr_lines[0]
            else:
                tail = " | ".join(list(self._logs[task_id])[-3:])
                task.error = f"评估进程退出码 {code}" + (f"：{tail[:200]}" if tail else "")

        task.updated_at = datetime.now()
        await self._emit(
            task_id,
            {"type": "job", "state": task.state, "stage": task.stage, "error": task.error},
        )

    def _build_result(
        self,
        task_id: str,
        request: EvalRequest,
        results_path: str,
        plot_dir: str,
        skipped: int,
    ) -> EvalResult | None:
        host_base = self._host_task_base(task_id)
        try:
            raw = json.loads((host_base / "results.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"[eval_service] 结果读取失败 {host_base / 'results.json'}: {exc}")
            return None
        summary = raw.get("summary", {})
        episodes = raw.get("episodes", [])
        action_dim = int(raw.get("action_dim", 0))
        joint_names = raw.get("joint_names") or []
        action_names = joint_names[:action_dim] or [f"joint_{i}" for i in range(action_dim)]
        n_episodes = int(summary.get("n_episodes", len(episodes)))

        # skipped：stdout 计数优先；解析不到用「请求集数 - 实际集数」兜底，禁止恒 0（v0.4）
        if skipped == 0 and request.episodes is not None:
            skipped = max(0, request.episodes - n_episodes)

        # plots：白名单 ^episode_\d{4,}\.png$，url 由文件名拼（算法 §6 #8 用真实集号）
        plots: list[EvalPlot] = []
        try:
            for path in sorted((host_base / "plots").glob("*.png")):
                if not PLOT_RE.match(path.name):
                    continue
                ep_match = re.search(r"episode_(\d+)", path.name)
                plots.append(
                    EvalPlot(
                        episode=int(ep_match.group(1)) if ep_match else -1,
                        name=path.name,
                        url=f"/api/v1/eval/{task_id}/plots/{path.name}",
                    )
                )
        except OSError:
            pass
        self._plots[task_id] = plots

        return EvalResult(
            task_id=task_id,
            model=request.model,
            checkpoint=request.checkpoint,
            dataset=request.dataset,
            policy_type=str(raw.get("policy_type", "")),
            action_dim=action_dim,
            action_names=[str(n) for n in action_names],
            episodes_evaluated=n_episodes,
            mse_overall=float(summary.get("mean_mse", 0.0)),
            per_dim_mse=[float(x) for x in summary.get("mean_mse_per_joint", [])],
            inference_freq=int(raw.get("inference_freq", request.inference_freq)),
            device=str(raw.get("device", request.device)),
            seed=int(raw.get("seed", request.seed)),
            results_path=results_path,
            summary=EvalSummary(
                n_episodes=n_episodes,
                mean_mse=float(summary.get("mean_mse", 0.0)),
                std_mse=float(summary.get("std_mse", 0.0)),
                min_mse=float(summary.get("min_mse", 0.0)),
                max_mse=float(summary.get("max_mse", 0.0)),
                mean_mse_per_joint=[float(x) for x in summary.get("mean_mse_per_joint", [])],
            ),
            episodes=[
                {
                    "episode": int(ep.get("episode", 0)),
                    "mse": float(ep.get("mse", 0.0)),
                    "mse_per_joint": [float(x) for x in ep.get("mse_per_joint", [])],
                    "n_steps": int(ep.get("n_steps", 0)),
                }
                for ep in episodes
            ],
            skipped=skipped,
            plots=plots,
            curve=None,
            episodes_requested=request.episodes,
        )

    def result(self, task_id: str) -> EvalResult | None:
        return self._results.get(task_id)

    def plot_path(self, task_id: str, filename: str) -> Path | None:
        if task_id not in self._tasks or not PLOT_RE.match(filename):
            return None
        candidate = self._host_task_base(task_id) / "plots" / filename
        return candidate if candidate.is_file() else None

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
        await self._publisher(f"tasks.{task_id}", {"task_id": task_id, "kind": "eval", **payload})


eval_service = EvalService()
