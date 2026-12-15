import { useEffect, useMemo, useRef, useState } from "react";
import { Cpu, Database, FileText, Play, RefreshCw, Square } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useRmeGatewayConfig } from "@/hooks/useRmeGatewayConfig";
import { useSimulation } from "@/hooks/useSimulation";

const selectClass =
  "flex h-9 w-full rounded-md border border-white/10 bg-black/25 px-2 text-sm text-white outline-none focus:border-accent/60";

export default function Simulation() {
  const {
    status,
    options,
    scene,
    setScene,
    logs,
    lastAction,
    busy,
    error,
    refresh,
    loadLogs,
    act,
    containerAct,
    recreate,
    collectTask,
    collectBusy,
    collectError,
    startCollect,
    refreshCollect,
    stopCollect,
  } = useSimulation();
  const { config: gatewayConfig } = useRmeGatewayConfig();
  const [robotId, setRobotId] = useState("");
  const [episodes, setEpisodes] = useState("3");
  const logRef = useRef<HTMLPreElement>(null);

  const episodeCount = Number(episodes);
  const episodesValid = Number.isInteger(episodeCount) && episodeCount >= 1 && episodeCount <= 200;

  const robots = useMemo(() => {
    const map = new Map<string, string>();
    options.forEach((option) => map.set(option.robot_id, option.robot_label));
    return Array.from(map.entries()).map(([id, label]) => ({ id, label }));
  }, [options]);

  const scenes = useMemo(() => options.filter((option) => option.robot_id === robotId), [options, robotId]);
  const selectedOption = options.find((option) => option.task === scene) ?? scenes[0] ?? null;
  const sceneChanged = Boolean(status?.task && scene && status.task !== scene);

  useEffect(() => {
    if (!robotId && selectedOption) {
      setRobotId(selectedOption.robot_id);
    }
  }, [robotId, selectedOption]);

  useEffect(() => {
    void loadLogs();
  }, [loadLogs]);

  useEffect(() => {
    if (!busy && !status?.scene_running) {
      return;
    }
    const timer = window.setInterval(() => void loadLogs(), 1000);
    return () => window.clearInterval(timer);
  }, [busy, status?.scene_running, loadLogs]);

  useEffect(() => {
    if (logRef.current) {
      logRef.current.scrollTop = logRef.current.scrollHeight;
    }
  }, [logs]);

  function handleRobotChange(value: string) {
    setRobotId(value);
    const first = options.find((option) => option.robot_id === value);
    if (first) {
      setScene(first.task);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-[28px] font-semibold text-white">仿真管理</h1>
          <p className="mt-1 text-sm text-muted">
            选择机型与仿真场景，启动并管理 Isaac Sim 容器；仿真对上层暴露 RME Gateway 兼容接口。
          </p>
        </div>
        <div className="flex gap-2">
          <Badge variant={gatewayConfig?.mode === "sim" ? "accent" : "muted"}>
            Gateway {gatewayConfig?.mode ?? "--"}
          </Badge>
          <Badge variant={status?.running ? "success" : "muted"}>
            {status?.running ? "运行中" : status?.exists ? "已停止" : "未创建"}
          </Badge>
          <Badge variant={status?.domain_isolated ? "success" : "danger"}>
            ROS 域 {status?.ros_domain_id ?? -1}/{status?.expected_ros_domain_id ?? 146}
          </Badge>
          {sceneChanged && <Badge variant="warning">场景待切换</Badge>}
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-danger/30 bg-danger/10 px-4 py-2 text-xs text-red-300">
          {error}
        </div>
      )}

      <Card className="border-accent/30 bg-accent/[0.06]">
        <CardContent className="flex flex-wrap items-center justify-between gap-4 py-4">
          <div className="min-w-0">
            <p className="meta-label">当前运行场景</p>
            <p className="mt-1 text-lg font-semibold text-white">
              {status?.scene_label || "未运行任何场景"}
            </p>
            <p className="mt-1 truncate font-mono text-[11px] text-muted">
              {status?.task || "--"}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={status?.scene_running ? "success" : "muted"}>
              {status?.scene_running ? "场景运行中" : "场景已停止"}
            </Badge>
            <Badge variant={status?.running ? "success" : "muted"}>
              {status?.name ?? "thinker-sim"} · {status?.status ?? "未知"}
            </Badge>
            <Badge variant="outline">{status?.image || "未加载镜像"}</Badge>
            {status?.robot_label && <Badge variant="accent">{status.robot_label}</Badge>}
            {status?.transport && <Badge variant="outline">{status.transport}</Badge>}
            <Button
              size="sm"
              variant="outline"
              onClick={() => void act("stop")}
              disabled={busy !== null || !status?.scene_running}
            >
              <Square className="h-3.5 w-3.5" />
              停止场景
            </Button>
            <Button size="sm" variant="ghost" onClick={() => void refresh()} disabled={busy !== null}>
              <RefreshCw className="h-3.5 w-3.5" />
              刷新
            </Button>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>容器管理</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Badge variant={status?.exists ? "success" : "muted"}>
              {status?.exists ? "容器已创建" : "容器未创建"}
            </Badge>
            <Badge variant={status?.running ? "success" : "muted"}>
              {status?.running ? "容器运行中" : "容器已停止"}
            </Badge>
            <span className="font-mono text-[11px] text-muted">
              {status?.name ?? "thinker-sim"} · {status?.status ?? "未知"}
            </span>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              onClick={() => void containerAct("start")}
              disabled={busy !== null || !status?.exists || status?.running}
            >
              <Play className="h-3.5 w-3.5" />
              启动容器
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={() => void containerAct("stop")}
              disabled={busy !== null || !status?.running}
            >
              <Square className="h-3.5 w-3.5" />
              停止容器
            </Button>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => void containerAct("restart")}
              disabled={busy !== null || !status?.exists}
            >
              <RefreshCw className="h-3.5 w-3.5" />
              重启容器
            </Button>
            <Button
              size="sm"
              variant={status?.domain_isolated ? "ghost" : "danger"}
              onClick={() => void recreate()}
              disabled={busy !== null || !status?.exists}
              title="强制重建容器以应用 ROS_DOMAIN_ID=146"
            >
              重建容器（域隔离）
            </Button>
          </div>
          <p className="w-full text-[11px] leading-relaxed text-muted">
            容器管理只启停当前容器并保持原场景；切换场景会按新 `UBT_SIM_TASK` 重建容器。
          </p>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
        <Card>
          <CardHeader>
            <CardTitle>启动配置</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <label className="flex flex-col gap-1">
                <span className="meta-label">机型</span>
                <select
                  className={selectClass}
                  value={robotId}
                  onChange={(event) => handleRobotChange(event.target.value)}
                >
                  {robots.map((robot) => (
                    <option key={robot.id} value={robot.id}>
                      {robot.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="meta-label">仿真场景</span>
                <select
                  className={selectClass}
                  value={scene}
                  onChange={(event) => setScene(event.target.value)}
                >
                  {scenes.map((option) => (
                    <option key={option.task} value={option.task}>
                      {option.scene_label} · {option.task}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <Input readOnly value={selectedOption?.description ?? "请选择机型与仿真场景"} />
            <div className="flex flex-wrap gap-2">
              <Button size="sm" onClick={() => void act("start", scene)} disabled={busy !== null || !scene}>
                <Play className="h-3.5 w-3.5" />
                {sceneChanged ? "按所选场景重启" : status?.scene_running ? "重新应用该场景" : "启动场景"}
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={() => void act("stop")}
                disabled={busy !== null || !status?.scene_running}
              >
                <Square className="h-3.5 w-3.5" />
                停止场景
              </Button>
              <Button size="sm" variant="ghost" onClick={() => void refresh()} disabled={busy !== null}>
                <RefreshCw className="h-3.5 w-3.5" />
                刷新状态
              </Button>
              <Button size="sm" variant="ghost" onClick={() => void loadLogs()}>
                <FileText className="h-3.5 w-3.5" />
                查看日志
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Cpu className="h-4 w-4 text-accent" />
              场景信息
            </CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-2 text-xs">
            {[
              { label: "机型", value: selectedOption?.robot_label || "--" },
              { label: "场景", value: selectedOption?.scene_label || "--" },
              { label: "Task ID", value: selectedOption?.task || "--" },
              { label: "手型", value: selectedOption?.hand_type || "默认" },
              { label: "Gateway", value: gatewayConfig?.mode || "--" },
            ].map((item) => (
              <div key={item.label} className="flex items-center justify-between rounded-md bg-white/[0.03] px-3 py-2">
                <span className="text-muted">{item.label}</span>
                <span className="truncate pl-2 font-mono text-[11px] text-gray-200">{item.value}</span>
              </div>
            ))}
            <p className="mt-1 rounded-md border border-white/10 bg-black/20 p-3 leading-relaxed text-muted">
              {selectedOption?.description || "选择机型与场景后查看说明。"}
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Database className="h-4 w-4 text-accent" />
            仿真采集
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <div className="flex flex-wrap items-end gap-3">
            <label className="flex flex-col gap-1 text-xs text-muted">
              采集集数（1~200）
              <Input
                type="number"
                min={1}
                max={200}
                value={episodes}
                onChange={(event) => setEpisodes(event.target.value)}
                className="h-9 w-28"
              />
            </label>
            <Button
              size="sm"
              onClick={() => void startCollect(scene || status?.task || "", episodeCount)}
              disabled={busy !== null || collectBusy || !episodesValid || !status?.scene_running || !status?.domain_isolated}
              title={!status?.domain_isolated ? "需先通过 ROS 域隔离门禁" : "场景运行后可触发采集"}
            >
              <Play className="h-3.5 w-3.5" />
              触发采集
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={() => collectTask && void refreshCollect(collectTask.task_id)}
              disabled={!collectTask || collectBusy}
            >
              <RefreshCw className="h-3.5 w-3.5" />
              刷新任务
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={() => collectTask && void stopCollect(collectTask.task_id)}
              disabled={!collectTask || collectBusy || !["queued", "running"].includes(collectTask.state)}
            >
              <Square className="h-3.5 w-3.5" />
              停止采集
            </Button>
            <span className="text-[11px] text-muted">
              {status?.domain_isolated ? `域隔离通过 · ${status.ros_domain_id}` : "域隔离未通过，禁止采集"}
            </span>
          </div>
          {!episodesValid && <p className="text-[11px] text-red-300">集数须在 1~200 之间</p>}
          {collectError && (
            <p className="rounded-md border border-red-500/30 bg-red-500/10 px-3 py-2 text-[11px] text-red-300">
              {collectError}
            </p>
          )}
          {collectTask ? (
            <div className="grid grid-cols-2 gap-2 rounded-md border border-white/10 bg-black/20 p-3 text-xs md:grid-cols-4">
              <div>任务 ID：<span className="font-mono text-cyan-300">{collectTask.task_id}</span></div>
              <div>状态：{collectTask.state}</div>
              <div className="col-span-2 truncate">阶段：{collectTask.stage || "--"}</div>
              <div>进度：{collectTask.progress < 0 ? "不可估算" : `${(collectTask.progress * 100).toFixed(0)}%`}</div>
              <div>
                集数：{collectTask.counters
                  ? `${collectTask.counters.done}/${collectTask.counters.total}（失败 ${collectTask.counters.failed}）`
                  : "--"}
              </div>
              <div className="col-span-2 truncate">产物：{collectTask.artifacts.output_dir || "--"}</div>
              {collectTask.error && <div className="col-span-2 text-red-300">错误：{collectTask.error}</div>}
            </div>
          ) : (
            <div className="rounded-md border border-dashed border-white/10 p-4 text-center text-[11px] text-muted">
              场景运行且域隔离通过后，可触发采集并在此查看进度与产物路径。
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center justify-between">
            <span className="flex items-center gap-2">
              <FileText className="h-4 w-4 text-accent" />
              仿真场景日志
            </span>
            <span className="flex items-center gap-2">
              <Badge variant={busy || status?.scene_running ? "success" : "muted"}>
                {busy || status?.scene_running ? "自动刷新" : "手动刷新"}
              </Badge>
              <Button size="sm" variant="ghost" onClick={() => void loadLogs()}>
                <RefreshCw className="h-3.5 w-3.5" />
                刷新日志
              </Button>
            </span>
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-2">
          {lastAction && (
            <p className="rounded-md border border-accent/20 bg-accent/5 px-3 py-2 font-mono text-[11px] text-cyan-300">
              最近操作：{lastAction}
            </p>
          )}
          <pre
            ref={logRef}
            className="max-h-[360px] overflow-auto rounded-md border border-white/10 bg-black/40 p-3 text-[11px] leading-relaxed text-gray-300"
          >
{logs || "暂无场景日志。启动场景后这里会自动刷新最近 200 行。"}
          </pre>
        </CardContent>
      </Card>
    </div>
  );
}
