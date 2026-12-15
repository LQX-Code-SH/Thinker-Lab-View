"""数据集、episode、帧、缩略图与视频接口。"""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response

from thinker_view.backend.config import settings
from thinker_view.backend.schemas import (
    ConvertRequest,
    DatasetInfo,
    EditRequest,
    EpisodeInfo,
    ExportRequest,
    ImportRequest,
    TaskInfo,
)
from thinker_view.backend.services.convert_service import convert_service
from thinker_view.backend.services.dataset_service import dataset_service
from thinker_view.backend.services.episode_media import episode_media
from thinker_view.backend.services.edit_service import edit_service
from thinker_view.backend.services.export_service import export_service
from thinker_view.backend.services.import_service import import_service

router = APIRouter(prefix="/datasets", tags=["datasets"])


def _valid_name(name: str) -> bool:
    return name not in {"", ".", ".."} and "/" not in name and "\\" not in name


@router.get("", response_model=list[DatasetInfo])
async def list_datasets() -> list[DatasetInfo]:
    return dataset_service.list()


# ---------------------------------------------------------------- R-003 §2.3 维度模板清单
# 注意：静态段必须在 /{name} 之前注册，否则 "dimension-profiles" 会被当作 name 吞掉。
@router.get("/dimension-profiles")
async def dimension_profiles() -> list[dict]:
    directory = settings.dimension_profiles_dir
    if not directory.exists():
        return []
    result: list[dict] = []
    for path in sorted(directory.glob("*.json")):
        try:
            result.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            print(f"[datasets] 维度模板读取失败，跳过 {path}: {exc}")
    return sorted(result, key=lambda item: str(item.get("id", "")))


# ---------------------------------------------------------------- R-003 §3 导入
@router.post("/import", response_model=DatasetInfo)
async def import_dataset(request: ImportRequest) -> DatasetInfo:
    info, error, status_code = await import_service.import_dataset(request)
    if info is None:
        raise HTTPException(status_code=status_code, detail=error or "导入失败")
    return info


@router.get("/{name}", response_model=DatasetInfo)
async def dataset_info(name: str) -> DatasetInfo:
    info = dataset_service.info(name) if _valid_name(name) else None
    if info is None:
        raise HTTPException(status_code=404, detail=f"数据集不存在: {name}")
    return info


@router.get("/{name}/episodes", response_model=list[EpisodeInfo])
async def episodes(name: str) -> list[EpisodeInfo]:
    if not _valid_name(name):
        raise HTTPException(status_code=400, detail="无效的数据集名称")
    return dataset_service.episodes(name)


def _media_context(name: str, episode: int) -> tuple[str, int, str]:
    info = dataset_service.info(name)
    if info is None or not info.cameras:
        raise HTTPException(status_code=404, detail="数据集或相机不存在")
    parquet = dataset_service.data_file(name)
    video = dataset_service.video_file(name, info.cameras[0])
    if parquet is None or video is None:
        raise HTTPException(status_code=404, detail="数据集视频或索引文件不存在")
    return str(parquet), info.fps, str(video)


@router.get("/{name}/episodes/{episode}/thumbnail")
async def thumbnail(name: str, episode: int) -> Response:
    parquet, fps, video = _media_context(name, episode)
    offset = episode_media.frame_offset(parquet, episode)
    data = episode_media.thumbnail_bytes(video, offset, fps)
    if data is None:
        raise HTTPException(status_code=404, detail="缩略图解码失败")
    return Response(content=data, media_type="image/jpeg")


@router.get("/{name}/episodes/{episode}/frame/{frame}")
async def frame(name: str, episode: int, frame: int) -> Response:
    parquet, fps, video = _media_context(name, episode)
    offset = episode_media.frame_offset(parquet, episode)
    from pathlib import Path

    data = episode_media.frame_bytes(Path(video), offset + frame, fps)
    if data is None:
        raise HTTPException(status_code=404, detail="视频帧解码失败")
    return Response(content=data, media_type="image/jpeg")


@router.get("/{name}/episodes/{episode}/motion")
async def motion(name: str, episode: int) -> dict[str, object]:
    return episode_media.motion(name, episode)


@router.get("/{name}/episodes/{episode}/video")
async def video(name: str, episode: int) -> FileResponse:
    _, _, path = _media_context(name, episode)
    return FileResponse(path, media_type="video/mp4")


# ---------------------------------------------------------------- 转换（契约 §5.2）
@router.post("/convert", response_model=TaskInfo)
async def convert_start(request: ConvertRequest) -> TaskInfo:
    """包装 `convert.sh`（HDF5 → LeRobot v3），在 train 容器内执行。"""
    task, error = await convert_service.start(request)
    if task is None:
        detail = error or "转换启动失败"
        status_code = 422 if (detail.startswith("配置文件不存在") or detail.startswith("fps ")) else 409
        raise HTTPException(status_code=status_code, detail=detail)
    return task


@router.get("/convert/{task_id}", response_model=TaskInfo)
async def convert_status(task_id: str) -> TaskInfo:
    task = convert_service.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"转换任务不存在: {task_id}")
    return task


@router.post("/convert/{task_id}/stop", response_model=TaskInfo)
async def convert_stop(task_id: str) -> TaskInfo:
    task = convert_service.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"转换任务不存在: {task_id}")
    if not await convert_service.stop(task_id):
        raise HTTPException(status_code=409, detail="任务已结束，无法停止")
    return task


# ---------------------------------------------------------------- R-003 §5 导出
@router.post("/{name}/export")
async def export_dataset(name: str, request: ExportRequest):
    if not _valid_name(name):
        raise HTTPException(status_code=400, detail="无效的数据集名称")
    result, error, status_code = await export_service.export(name, request)
    if result is None:
        raise HTTPException(status_code=status_code, detail=error or "导出失败")
    return result


# ---------------------------------------------------------------- R-003 §4 编辑
@router.post("/{name}/edit", response_model=TaskInfo)
async def edit_start(name: str, request: EditRequest) -> TaskInfo:
    if not _valid_name(name):
        raise HTTPException(status_code=400, detail="无效的数据集名称")
    task, error, status_code = await edit_service.start(name, request)
    if task is None:
        raise HTTPException(status_code=status_code, detail=error or "编辑启动失败")
    return task


@router.get("/edit/{task_id}", response_model=TaskInfo)
async def edit_status(task_id: str) -> TaskInfo:
    task = edit_service.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"编辑任务不存在: {task_id}")
    return task


@router.get("/edit/{task_id}/logs")
async def edit_logs(task_id: str, limit: int = 200) -> list[str]:
    if edit_service.get(task_id) is None:
        raise HTTPException(status_code=404, detail=f"编辑任务不存在: {task_id}")
    return edit_service.logs(task_id, limit)


@router.post("/edit/{task_id}/stop", response_model=TaskInfo)
async def edit_stop(task_id: str) -> TaskInfo:
    task = edit_service.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"编辑任务不存在: {task_id}")
    if not await edit_service.stop(task_id):
        raise HTTPException(status_code=409, detail="任务已结束，无法停止")
    return task
