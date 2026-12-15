"""评估任务接口（契约 §5.3 / T-007）。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from thinker_view.backend.schemas import EvalRequest, EvalResult, TaskInfo
from thinker_view.backend.services.eval_service import eval_service

router = APIRouter(prefix="/eval", tags=["eval"])


@router.post("", response_model=TaskInfo)
async def eval_start(request: EvalRequest) -> TaskInfo:
    task, error, status_code = await eval_service.start(request)
    if task is None:
        raise HTTPException(status_code=status_code, detail=error or "评估启动失败")
    return task


@router.get("/{task_id}", response_model=TaskInfo)
async def eval_status(task_id: str) -> TaskInfo:
    task = eval_service.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"评估任务不存在: {task_id}")
    return task


@router.post("/{task_id}/stop", response_model=TaskInfo)
async def eval_stop(task_id: str) -> TaskInfo:
    task = eval_service.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"评估任务不存在: {task_id}")
    if not await eval_service.stop(task_id):
        raise HTTPException(status_code=409, detail="任务已结束，无法停止")
    return task


@router.get("/{task_id}/result", response_model=EvalResult)
async def eval_result(task_id: str) -> EvalResult:
    task = eval_service.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"评估任务不存在: {task_id}")
    result = eval_service.result(task_id)
    if result is None:
        raise HTTPException(status_code=409, detail="评估尚未成功完成，暂无结果")
    return result


@router.get("/{task_id}/plots/{filename}")
async def eval_plot(task_id: str, filename: str) -> FileResponse:
    path = eval_service.plot_path(task_id, filename)
    if path is None:
        raise HTTPException(status_code=404, detail=f"曲线图不存在: {filename}")
    return FileResponse(path, media_type="image/png")
