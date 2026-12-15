"""FastAPI 组装：路由注册、静态前端挂载、RME 同源反代与事件订阅。"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import websockets
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from thinker_view import __version__
from thinker_view.backend.config import settings
from thinker_view.backend.event_bus import ConnectionManager
from thinker_view.backend.robot.rme_client import rme_client
from thinker_view.backend.routers import datasets, eval as eval_router, health, hub, inference, jobs, recording, rme, robot_configs, simulation, system, training
from thinker_view.backend.services.collect_service import collect_service
from thinker_view.backend.services.convert_service import convert_service
from thinker_view.backend.services.edit_service import edit_service
from thinker_view.backend.services.eval_service import eval_service
from thinker_view.backend.services.inference_service import inference_service
from thinker_view.backend.services.job_registry import job_registry

manager = ConnectionManager(queue_size=settings.event_queue_size)


@asynccontextmanager
async def lifespan(app: FastAPI):
    for path in (settings.data_dir, settings.output_dir, settings.model_dir, settings.config_dir):
        path.mkdir(parents=True, exist_ok=True)
    app.state.manager = manager
    job_registry.set_publisher(manager.publish_event)
    inference_service.set_publisher(manager.publish_event)
    collect_service.set_publisher(manager.publish_event)
    convert_service.set_publisher(manager.publish_event)
    edit_service.set_publisher(manager.publish_event)
    eval_service.set_publisher(manager.publish_event)
    print(f"[labview] 启动 {settings.app_name} v{__version__}, transport={settings.robot_transport}")
    yield
    print("[labview] 已停止")


app = FastAPI(title=settings.app_name, version=__version__, lifespan=lifespan)

app.include_router(health.router, prefix=settings.api_prefix)
app.include_router(system.router, prefix=settings.api_prefix)
app.include_router(rme.router, prefix=settings.api_prefix)
app.include_router(datasets.router, prefix=settings.api_prefix)
app.include_router(jobs.router, prefix=settings.api_prefix)
app.include_router(hub.router, prefix=settings.api_prefix)
app.include_router(recording.router, prefix=settings.api_prefix)
app.include_router(robot_configs.router, prefix=settings.api_prefix)
app.include_router(inference.router, prefix=settings.api_prefix)
app.include_router(simulation.router, prefix=settings.api_prefix)
app.include_router(training.router, prefix=settings.api_prefix)
app.include_router(eval_router.router, prefix=settings.api_prefix)


@app.get(f"{settings.api_prefix}/info")
async def info() -> dict[str, object]:
    return {
        "name": settings.app_name,
        "version": __version__,
        "api_prefix": settings.api_prefix,
        "transport": settings.robot_transport,
        "execution_target": settings.execution_target,
        "rme_mode": settings.rme_mode,
    }


@app.websocket(f"{settings.api_prefix}/ws/{{topic}}")
async def events(websocket: WebSocket, topic: str) -> None:
    await manager.connect(websocket, topic)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await manager.disconnect(websocket, topic)


async def _proxy(request: Request, base_url: str, path: str) -> Response:
    """将 /rme 与 /rme-station 反向代理到容器内的 RME 服务。"""
    url = f"{base_url.rstrip('/')}/{path.lstrip('/')}"
    async with httpx.AsyncClient(timeout=settings.rme_request_timeout) as client:
        try:
            upstream = await client.request(
                method=request.method,
                url=url,
                params=dict(request.query_params),
                headers={"host": request.headers.get("host", "localhost")},
                content=await request.body(),
            )
        except httpx.HTTPError as exc:
            return JSONResponse(
                status_code=502,
                content={"detail": f"RME 上游不可达: {exc}"},
            )
    excluded = {"content-length", "transfer-encoding", "connection"}
    headers = {k: v for k, v in upstream.headers.items() if k.lower() not in excluded}
    return Response(content=upstream.content, status_code=upstream.status_code, headers=headers)


@app.api_route("/rme-station/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def rme_station_proxy(request: Request, path: str) -> Response:
    return await _proxy(request, settings.rme_station_url, path)


_rme_dist = Path("/rme/dist")
if settings.rme_mode == "embedded" and (_rme_dist / "index.html").exists():
    app.mount("/rme", StaticFiles(directory=_rme_dist, html=True), name="rme-gui")
else:

    @app.api_route("/rme/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
    async def rme_gui_proxy(request: Request, path: str) -> Response:
        return await _proxy(request, settings.rme_gui_url, path)


@app.websocket("/ws")
async def rme_station_ws_proxy(websocket: WebSocket) -> None:
    """直接访问 8000 端口时，把 RME 前端的 /ws 代理到 station。"""
    await websocket.accept()
    base = rme_client.ws_base_url()
    query = websocket.url.query
    upstream_url = f"{base}?{query}" if query else base
    try:
        async with websockets.connect(upstream_url, open_timeout=settings.rme_request_timeout) as upstream:
            async def client_to_upstream() -> None:
                async for text in websocket.iter_text():
                    await upstream.send(text)

            async def upstream_to_client() -> None:
                async for message in upstream:
                    if isinstance(message, bytes):
                        await websocket.send_bytes(message)
                    else:
                        await websocket.send_text(message)

            done, pending = await asyncio.wait(
                [asyncio.create_task(client_to_upstream()), asyncio.create_task(upstream_to_client())],
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
    except Exception as exc:
        await websocket.close(code=1011, reason=f"RME WS 代理失败: {exc}")


_frontend = settings.frontend_dir
if _frontend is None:
    candidate = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    _frontend = candidate if candidate.exists() else None

if _frontend is not None and (_frontend / "assets").exists():
    app.mount("/assets", StaticFiles(directory=_frontend / "assets"), name="assets")

    @app.get("/{full_path:path}", response_class=HTMLResponse, include_in_schema=False)
    async def spa(full_path: str) -> FileResponse:
        return FileResponse(_frontend / "index.html")
else:
    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def frontend_not_built() -> HTMLResponse:
        return HTMLResponse(
            "<html><body style='font-family:sans-serif;background:#0B1220;color:#E5E7EB;padding:40px'>"
            "<h1>Thinker-IL-LabView</h1>"
            "<p>后端已就绪，前端产物尚未构建。请在 thinker_view/frontend 执行 npm run build。</p>"
            "<p>API 文档位于 /docs，健康检查位于 /api/v1/health。</p>"
            "</body></html>"
        )
