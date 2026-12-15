"""R-003 数据集编辑任务服务（契约 §4 / T-014）。

op 分发 + job_registry 同构的 TaskInfo 异步任务 + 前置校验表 + 调 T-012 slice_features CLI：
- 在 train 容器内 `docker exec` 运行 lerobot-edit-dataset（须带 PYTHONPATH，cd /tmp）；
- 6 种 op 中阶段 1 仅 slice_features 可用，其余 5 种返回 422「阶段 2 未实现」；
- 输出新数据集，源零改动；同源并发互斥；WS 推 tasks.<task_id>。
"""

from __future__ import annotations

import asyncio
import json
import shlex
import shutil
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable
from uuid import uuid4

from thinker_view.backend.config import settings
from thinker_view.backend.schemas import EditRequest, TaskArtifacts, TaskInfo
from thinker_view.backend.services.dataset_service import dataset_service
from thinker_view.backend.services.import_service import within_allowed

Publisher = Callable[[str, dict[str, Any]], Awaitable[None]]

EDIT_CLI = "/lerobot/.venv/bin/lerobot-edit-dataset"
# 阶段 2 才支持的 op（契约 §0/§4.3）——recompute_stats 随 slice 内部执行，不单独开放
STAGE2_OPS = {"remove_feature", "split", "merge", "delete_episodes", "recompute_stats"}
OPS = {"slice_features"} | STAGE2_OPS
IMAGE_PREFIX = "observation.images."


class EditService:
    def __init__(self) -> None:
        self._tasks: dict[str, TaskInfo] = {}
        self._processes: dict[str, asyncio.subprocess.Process] = {}
        self._logs: dict[str, deque[str]] = {}
        self._active_sources: dict[str, str] = {}  # source name -> task_id（并发互斥）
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

    # ---------------------------------------------------------------- 前置校验（契约 §4.2）
    def _validate(self, name: str, request: EditRequest) -> tuple[dict[str, Any] | None, str | None, int]:
        """返回 (校验后的上下文, error_detail, status_code)；出错时上下文为 None。"""
        op = request.op
        if op not in OPS:
            return None, f"未知编辑操作: {op}", 422
        if op in STAGE2_OPS:
            return None, f"该操作属于阶段 2，当前未实现: {op}", 422

        info = dataset_service.info(name)
        if info is None:
            return None, f"数据集不存在: {name}", 404
        src_root = settings.data_dir / name
        if not (src_root / "meta" / "info.json").is_file():
            return None, f"数据集不存在或缺少 meta/info.json: {name}", 404

        params = request.params
        features = params.get("features") or ["observation.state", "action"]
        if not isinstance(features, list) or not features:
            return None, "features 必须是非空数组", 422
        for feat in features:
            if not isinstance(feat, str) or feat.startswith(IMAGE_PREFIX):
                return None, f"feature 不支持切片（仅 1-D 数值向量）: {feat}", 422

        # 读取源各 feature 的 names/shape（action 的通道名可能与 state 不同）
        raw = json.loads((src_root / "meta" / "info.json").read_text(encoding="utf-8"))
        feat_defs = raw.get("features", {})
        feature_names: dict[str, list[str]] = {}
        feature_dims: dict[str, int] = {}
        for feat in features:
            definition = feat_defs.get(feat)
            if definition is None:
                return None, f"源数据集无此 feature: {feat}", 422
            shape = definition.get("shape") or []
            names = definition.get("names") or []
            if len(shape) != 1 or not isinstance(shape[0], int) or shape[0] < 1:
                return None, f"feature 不是 1-D 数值向量，不可切片: {feat}", 422
            if names and len(names) != shape[0]:
                return None, f"feature 的 names 与 shape 不一致: {feat}", 422
            feature_names[feat] = [str(n) for n in names] or [str(i) for i in range(shape[0])]
            feature_dims[feat] = int(shape[0])

        indices = params.get("indices")
        names = params.get("names")
        if (indices is None) == (names is None):
            return None, "indices 与 names 二选一，且不可同时提供", 422

        # 以第一个 feature 的通道列表校验（CLI 对 features 使用同一组 names/indices）
        ref_feat = features[0]
        ref_names = feature_names[ref_feat]
        ref_dim = feature_dims[ref_feat]
        if names is not None:
            if not isinstance(names, list) or not names:
                return None, "切片结果不能为空，至少保留 1 维", 422
            if any(not isinstance(n, str) for n in names):
                return None, "names 必须为字符串数组", 422
            if len(set(names)) != len(names):
                dup = next(n for n in names if names.count(n) > 1)
                return None, f"通道名不允许重复: {dup}", 422
            unknown = [n for n in names if n not in ref_names]
            if unknown:
                return None, f"未知通道名: {unknown[0]}（可用: {', '.join(ref_names)}）", 422
            selected = [ref_names.index(n) for n in names]
        else:
            if not isinstance(indices, list) or not indices:
                return None, "切片结果不能为空，至少保留 1 维", 422
            if any(not isinstance(i, int) or isinstance(i, bool) for i in indices):
                return None, "indices 必须为整数数组", 422
            if len(set(indices)) != len(indices):
                dup = next(i for i in indices if indices.count(i) > 1)
                return None, f"索引不允许重复: {dup}", 422
            oob = [i for i in indices if i < 0 or i >= ref_dim]
            if oob:
                return None, f"索引越界: {oob[0]}（有效范围 0~{ref_dim - 1}）", 422
            selected = list(indices)

        # 其它 feature 维度须一致，否则同一组索引不可用（CLI 不支持逐 feature 不同子集）
        for feat in features[1:]:
            if feature_dims[feat] != ref_dim:
                return None, f"features 维度不一致，无法使用同一组切片: {feat}（{feature_dims[feat]} vs {ref_dim}）", 422

        new_repo_id = params.get("new_repo_id")
        if not new_repo_id or not isinstance(new_repo_id, str) or "/" in new_repo_id or "\\" in new_repo_id:
            return None, f"无效的 new_repo_id: {new_repo_id}", 422
        if new_repo_id == name:
            return None, "new_repo_id 不得与源数据集同名（禁止 in-place 改源）", 422
        new_root = params.get("new_root") or str(settings.data_dir / new_repo_id)
        if not within_allowed(Path(new_root)):
            return None, f"new_root 不在允许目录内: {new_root}", 422
        if Path(new_root).exists():
            return None, f"目标数据集已存在: {new_repo_id}", 409

        if name in self._active_sources:
            return None, f"源数据集 {name} 有正在进行的编辑任务，请等待完成", 409

        # no-op：选中全量且顺序一致 → 不产新数据集
        is_full = selected == list(range(ref_dim))
        return {
            "features": features,
            "indices": indices,
            "names": names,
            "new_repo_id": new_repo_id,
            "new_root": new_root,
            "src_root": str(src_root),
            "is_noop": is_full,
        }, None, 200

    # ---------------------------------------------------------------- 启动
    def build_argv(self, name: str, ctx: dict[str, Any]) -> list[str]:
        """构造容器内 lerobot-edit-dataset 命令；JSON 数组用 shlex.quote 防注入。"""
        parts = [
            "cd /tmp && PYTHONPATH=/thinker_il/lerobot/src HF_HUB_OFFLINE=1",
            EDIT_CLI,
            "--repo_id", shlex.quote(name),
            "--root", shlex.quote(ctx["src_root"]),
            "--new_repo_id", shlex.quote(ctx["new_repo_id"]),
            "--new_root", shlex.quote(ctx["new_root"]),
            "--operation.type", "slice_features",
            "--operation.features", shlex.quote(json.dumps(ctx["features"])),
        ]
        if ctx["names"] is not None:
            parts += ["--operation.names", shlex.quote(json.dumps(ctx["names"]))]
        else:
            parts += ["--operation.indices", shlex.quote(json.dumps(ctx["indices"]))]
        script = " ".join(parts)
        return ["docker", "exec", "-i", settings.train_container, "bash", "-lc", script]

    async def start(self, name: str, request: EditRequest) -> tuple[TaskInfo | None, str | None, int]:
        ctx, error, status_code = self._validate(name, request)
        if ctx is None:
            return None, error, status_code

        task_id = uuid4().hex[:10]
        now = datetime.now()
        task = TaskInfo(
            task_id=task_id,
            kind="edit",
            state="running",
            stage="启动编辑",
            progress=0.0,
            created_at=now,
            updated_at=now,
            params={"name": name, **request.model_dump()},
            artifacts=TaskArtifacts(output_dir=ctx["new_root"]),
        )

        # no-op：直接成功，不产新数据集、不启动子进程
        if ctx["is_noop"]:
            task.state = "succeeded"
            task.stage = "维度无变化，未产生新数据集"
            task.progress = 1.0
            task.artifacts = TaskArtifacts()
            task.updated_at = datetime.now()
            self._tasks[task_id] = task
            self._logs[task_id] = deque(maxlen=settings.log_queue_size)
            await self._emit(task_id, {"type": "job", "state": "succeeded", "stage": task.stage})
            return task, None, 200

        argv = self.build_argv(name, ctx)
        try:
            process = await asyncio.create_subprocess_exec(
                *argv,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except OSError as exc:
            return None, f"编辑进程启动失败: {exc}", 409

        task.artifacts.dataset = ctx["new_repo_id"]
        self._tasks[task_id] = task
        self._processes[task_id] = process
        self._logs[task_id] = deque(maxlen=settings.log_queue_size)
        self._active_sources[name] = task_id

        asyncio.create_task(self._pump(task_id, name, process))
        await self._emit(task_id, {"type": "job", "state": "running", "stage": task.stage})
        return task, None, 200

    # ---------------------------------------------------------------- 运行
    async def _pump(self, task_id: str, name: str, process: asyncio.subprocess.Process) -> None:
        task = self._tasks[task_id]
        first_error: str | None = None
        if process.stdout is not None:
            async for raw in process.stdout:
                line = (raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw).rstrip()
                self._logs[task_id].append(line)
                text = line.strip()
                if "ValueError:" in text and first_error is None:
                    first_error = text.split("ValueError:", 1)[1].strip()
                if text:
                    task.stage = text[:120]
                    task.updated_at = datetime.now()
                await self._emit(task_id, {"type": "log", "line": line})

        code = await process.wait()
        ok = code == 0
        task.state = "succeeded" if ok else "failed"
        task.stage = "编辑完成，已生成新数据集" if ok else f"编辑失败（退出码 {code}）"
        task.progress = 1.0 if ok else 0.0
        if not ok:
            tail = " | ".join(list(self._logs[task_id])[-3:])
            task.error = first_error or (f"编辑进程退出码 {code}" + (f"：{tail[:200]}" if tail else ""))
            # 失败清理半成品：删掉本次新建的目标目录，不留脏数据集
            out_dir = task.artifacts.output_dir
            if out_dir:
                try:
                    await asyncio.to_thread(shutil.rmtree, out_dir, True)
                except OSError:
                    pass
            dataset_service.invalidate()
        else:
            dataset_service.invalidate()
        task.updated_at = datetime.now()
        self._active_sources.pop(name, None)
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
        # 容器内终止 CLI 进程，避免 docker exec 客户端退出后留下孤儿（DEF-M1-001 范式）
        await asyncio.create_subprocess_exec(
            "docker", "exec", settings.train_container, "bash", "-c",
            'pkill -9 -f "[l]erobot-edit-dataset" 2>/dev/null; exit 0',
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        task.state = "stopped"
        task.stage = "已停止"
        task.updated_at = datetime.now()
        self._active_sources = {k: v for k, v in self._active_sources.items() if v != task_id}
        await self._emit(task_id, {"type": "job", "state": "stopped", "stage": task.stage})
        return True

    async def _emit(self, task_id: str, payload: dict[str, Any]) -> None:
        if self._publisher is None:
            return
        await self._publisher(f"tasks.{task_id}", {"task_id": task_id, "kind": "edit", **payload})


edit_service = EditService()
