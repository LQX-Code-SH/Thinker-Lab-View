"""R-003 数据集导入（契约 §3）：v3 校验 + 登记，HDF5 一律 422 指向接入层。"""

from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path

from thinker_view.backend.config import settings
from thinker_view.backend.schemas import DatasetInfo, ImportRequest
from thinker_view.backend.services.dataset_service import dataset_service

# 允许作为导入来源的根路径（契约 §3.2 IM04：拒绝 ../.. 越权、/etc 等）
_ALLOWED_ROOTS = (
    settings.data_dir,
    settings.sim_dataset_dir,
    settings.output_dir,
    Path("/tmp"),
)

_SOURCES = {"local_path", "hub_repo", "upload"}
_HDF5_SUFFIXES = {".hdf5", ".h5"}


def valid_name(name: str) -> bool:
    return name not in {"", ".", ".."} and "/" not in name and "\\" not in name


def within_allowed(path: Path) -> bool:
    try:
        resolved = path.resolve()
    except OSError:
        return False
    return any(resolved.is_relative_to(root.resolve()) for root in _ALLOWED_ROOTS)


def looks_like_hdf5(path: Path) -> bool:
    """契约 IM02：hdf5 文件后缀，或目录内含 trajectory.hdf5 / 任意 hdf5（优先于缺 info.json）。"""
    if path.is_file():
        return path.suffix.lower() in _HDF5_SUFFIXES
    if path.is_dir():
        if (path / "trajectory.hdf5").exists():
            return True
        try:
            for child in path.iterdir():
                if child.is_file() and child.suffix.lower() in _HDF5_SUFFIXES:
                    return True
                if child.is_dir():
                    for grand in child.iterdir():
                        if grand.is_file() and grand.suffix.lower() in _HDF5_SUFFIXES:
                            return True
        except OSError:
            pass
    return False


class ImportService:
    async def import_dataset(self, request: ImportRequest) -> tuple[DatasetInfo | None, str | None, int]:
        """返回 (info, error_detail, status_code)；成功时 error_detail=None。"""
        if request.source not in _SOURCES:
            return None, f"不支持的导入来源: {request.source}（阶段 1 仅支持 local_path）", 422
        if request.source in {"hub_repo", "upload"}:
            return None, f"阶段 1 不支持 {request.source} 导入，请使用 local_path", 422
        if not request.path:
            return None, "source=local_path 时必须提供 path", 422

        src = Path(request.path)
        # IM02 平台边界（P0）：HDF5 判定必须早于「缺 info.json」
        if looks_like_hdf5(src):
            return None, (
                "仅接受 LeRobot v3 数据集；HDF5 请先经接入层"
                "（convert.sh / POST /datasets/convert）转换为 v3"
            ), 422
        if not src.exists():
            return None, f"导入路径不存在: {request.path}", 404
        if not within_allowed(src):
            return None, f"导入路径越权或不在允许目录内: {request.path}", 422

        info_path = src / "meta" / "info.json"
        if not info_path.is_file():
            return None, "v3 结构不完整：缺少 meta/info.json", 422
        try:
            data = json.loads(info_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return None, f"meta/info.json 解析失败: {exc}", 422

        version = str(data.get("codebase_version", "")).removeprefix("v")
        if version != "3.0":
            return None, f"不支持的数据集版本: {data.get('codebase_version')}，仅接受 v3.0", 422
        if not (src / "data").is_dir() or not (src / "videos").is_dir():
            return None, "v3 结构不完整：缺少 data/ 或 videos/", 422

        features = data.get("features", {})
        missing = [key for key in ("observation.state", "action") if key not in features]
        if missing:
            return None, f"features 不完整或不可导入: 缺少 {', '.join(missing)}", 422
        for key in ("observation.state", "action"):
            shape = features.get(key, {}).get("shape") or []
            if len(shape) != 1 or not isinstance(shape[0], int) or shape[0] < 1:
                return None, f"feature 不是 1-D 数值向量，不可导入: {key}", 422

        repo_id = request.repo_id or src.name
        if not valid_name(repo_id):
            return None, "无效的数据集名称", 400

        target = settings.data_dir / repo_id
        if target.exists():
            return None, f"数据集已存在: {repo_id}，导入不覆盖现有数据集", 409

        # 登记：源已在目标位直接用；否则复制到 data_dir/<repo_id>（不修改源）
        if src.resolve() != target.resolve():
            try:
                await asyncio.to_thread(shutil.copytree, src, target)
            except OSError as exc:
                return None, f"导入登记失败（复制源目录出错）: {exc}", 409

        dataset_service.invalidate()
        info = dataset_service.info(repo_id)
        if info is None:
            return None, f"导入后无法解析数据集信息: {repo_id}", 409
        return info, None, 200


import_service = ImportService()
