"""R-003 数据集导出（契约 §5）：本地 v3 目录 + Hub 上传，始终 v3。"""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

from thinker_view.backend.config import settings
from thinker_view.backend.schemas import ExportInfo, ExportRequest, HubTask
from thinker_view.backend.services.dataset_service import dataset_service
from thinker_view.backend.services.hub_service import hub_service
from thinker_view.backend.services.import_service import valid_name, within_allowed


class ExportService:
    async def export(self, name: str, request: ExportRequest) -> tuple[ExportInfo | HubTask | None, str | None, int]:
        """返回 (result, error_detail, status_code)；成功时 error_detail=None。"""
        if request.format != "v3":
            return None, f"不支持的导出格式: {request.format}，平台仅导出 v3", 422
        if request.target not in {"local_path", "hub_repo"}:
            return None, f"不支持的导出目标: {request.target}（local_path | hub_repo）", 422
        info = dataset_service.info(name)
        if info is None:
            return None, f"数据集不存在: {name}", 404
        source = settings.data_dir / name

        if request.target == "local_path":
            if not request.path:
                return None, "target=local_path 时必须提供 path", 422
            dest = Path(request.path)
            if not within_allowed(dest):
                return None, f"导出路径越权或不在允许目录内: {request.path}", 422
            if not dest.parent.is_dir():
                return None, f"导出目标父目录不存在: {dest.parent}", 422
            if dest.exists():
                return None, f"导出目标已存在: {request.path}", 409
            try:
                await asyncio.to_thread(shutil.copytree, source, dest)
            except OSError as exc:
                return None, f"导出失败（复制出错）: {exc}", 409
            return ExportInfo(
                name=name,
                target_path=str(dest),
                format="v3",
                codebase_version=info.codebase_version,
            ), None, 200

        # hub_repo：前置 token 校验，复用 hub_service.upload(kind=dataset)
        if not hub_service.token:
            return None, "HF_TOKEN 未配置，请先登录 Hub", 409
        repo_id = request.repo_id or name
        if not repo_id or "/" in repo_id or not valid_name(repo_id):
            return None, f"无效的 repo_id: {repo_id}", 422
        task = await hub_service.upload("dataset", str(source), repo_id, request.private)
        return task, None, 200


export_service = ExportService()
