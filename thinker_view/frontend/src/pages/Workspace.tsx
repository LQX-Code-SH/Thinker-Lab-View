import { useCallback, useEffect, useState } from "react";
import { CircleStop, Play, Siren, RefreshCw, AlertCircle } from "lucide-react";
import { RmeWorkbenchPanel } from "@/components/robot/RmeWorkbenchPanel";
import { RobotStatusPanel } from "@/components/robot/RobotStatusPanel";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useRobotStatus } from "@/hooks/useRobotStatus";
import { api } from "@/lib/apiClient";
import { getOwnerId } from "@/lib/robotRegistry";
import type { RecordStatus } from "@/lib/types";

type StateSource = "rme_status" | "action_echo" | "state_delta";
type ActionSource = "action_echo" | "gui_capture" | "state_delta";

function parsePositiveInt(value: string, label: string): number {
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed <= 0) throw new Error(`${label}必须为正整数`);
  return parsed;
}

export default function Workspace() {
  const { status, lease, refresh } = useRobotStatus();
  const [estopOpen, setEstopOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [recording, setRecording] = useState<RecordStatus | null>(null);
  const [datasetName, setDatasetName] = useState(`dex_sim_${new Date().toISOString().slice(0, 10).replace(/-/g, "")}`);
  const [taskName, setTaskName] = useState("pick_apple");
  const [fps, setFps] = useState("30");
  const [maxFrames, setMaxFrames] = useState("1200");
  const [stateSource, setStateSource] = useState<StateSource>("rme_status");
  const [actionSource, setActionSource] = useState<ActionSource>("action_echo");
  const [cameras, setCameras] = useState("head");
  const canControl = Boolean(status.connected && lease?.can_control && !status.estopped);

  const refreshRecording = useCallback(() => {
    api.get<RecordStatus>("/recording/status").then(setRecording).catch(() => undefined);
  }, []);

  useEffect(() => {
    refreshRecording();
    const timer = setInterval(refreshRecording, 2000);
    return () => clearInterval(timer);
  }, [refreshRecording]);

  const startRecording = async () => {
    if (!canControl) return;
    let parsedFps: number;
    let parsedMaxFrames: number;
    try {
      parsedFps = parsePositiveInt(fps, "帧率");
      parsedMaxFrames = parsePositiveInt(maxFrames, "最大帧数");
    } catch (e) {
      setError((e as Error).message);
      return;
    }
    setBusy(true); setError(null);
    try {
      const result = await api.post<RecordStatus>("/recording/start", {
        robot_id: status.robot_id,
        rme_device_id: status.robot_id,
        dataset_name: datasetName,
        task_name: taskName,
        fps: parsedFps,
        max_frames: parsedMaxFrames,
        state_source: stateSource,
        action_source: actionSource,
        cameras: cameras.split(",").map((item) => item.trim()).filter(Boolean),
      });
      setRecording(result);
    } catch (e) { setError(`开始录制失败: ${(e as Error).message}`); }
    finally { setBusy(false); }
  };

  const stopRecording = async () => {
    setBusy(true);
    try { setRecording(await api.post<RecordStatus>("/recording/stop", {})); }
    catch (e) { setError(`停止录制失败: ${(e as Error).message}`); }
    finally { setBusy(false); }
  };

  const confirmEstop = async () => {
    setBusy(true); setError(null);
    try {
      await api.post("/rme/estop", { robot_id: status.robot_id, enabled: true });
      await refresh();
      setEstopOpen(false);
    } catch (e) { setError(`急停下发失败: ${(e as Error).message}`); }
    finally { setBusy(false); }
  };

  const clearEstop = async () => {
    setBusy(true); setError(null);
    try {
      await api.post("/rme/estop", { robot_id: status.robot_id, enabled: false });
      await refresh();
    } catch (e) { setError(`解除急停失败: ${(e as Error).message}`); }
    finally { setBusy(false); }
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-[28px] font-semibold text-white">机器人工作台</h1>
          <p className="mt-1 text-sm text-muted">
            RME GUI 负责遥操作，LabView 负责状态同步、租约互斥、录制接入与部署闭环。
          </p>
        </div>
        <Badge variant={canControl ? "success" : "danger"}>
          {canControl ? "可操作" : "控制已锁定"}
        </Badge>
      </div>

      {error && (
        <div className="flex gap-2 rounded-md border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" /> {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
        <RmeWorkbenchPanel status={status} canControl={canControl} deviceId={status.robot_id} />
        <div className="flex flex-col gap-4">
          <RobotStatusPanel status={status} />
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center justify-between">
                录制控制
                <Button size="sm" variant="ghost" onClick={refreshRecording} title="刷新录制状态">
                  <RefreshCw className="h-3 w-3" />
                </Button>
              </CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-2">
              <label className="flex flex-col gap-1 text-xs text-muted">
                数据集名称
                <Input value={datasetName} onChange={(e) => setDatasetName(e.target.value)} disabled={recording?.recording} className="font-mono text-[11px]" />
              </label>
              <div className="grid grid-cols-2 gap-2">
                <label className="flex flex-col gap-1 text-xs text-muted">
                  任务名
                  <Input value={taskName} onChange={(e) => setTaskName(e.target.value)} disabled={recording?.recording} className="text-[11px]" />
                </label>
                <label className="flex flex-col gap-1 text-xs text-muted">
                  相机（逗号分隔）
                  <Input value={cameras} onChange={(e) => setCameras(e.target.value)} disabled={recording?.recording} className="text-[11px]" />
                </label>
                <label className="flex flex-col gap-1 text-xs text-muted">
                  帧率
                  <Input type="number" min={1} value={fps} onChange={(e) => setFps(e.target.value)} disabled={recording?.recording} className="text-[11px]" />
                </label>
                <label className="flex flex-col gap-1 text-xs text-muted">
                  最大帧数
                  <Input type="number" min={1} value={maxFrames} onChange={(e) => setMaxFrames(e.target.value)} disabled={recording?.recording} className="text-[11px]" />
                </label>
                <label className="flex flex-col gap-1 text-xs text-muted">
                  状态来源
                  <select
                    value={stateSource}
                    onChange={(e) => setStateSource(e.target.value as StateSource)}
                    disabled={recording?.recording}
                    className="rounded-md border border-white/10 bg-black/30 px-2 py-1.5 text-[11px] text-white disabled:opacity-50"
                  >
                    <option value="rme_status">rme_status</option>
                    <option value="action_echo">action_echo</option>
                    <option value="state_delta">state_delta</option>
                  </select>
                </label>
                <label className="flex flex-col gap-1 text-xs text-muted">
                  动作来源
                  <select
                    value={actionSource}
                    onChange={(e) => setActionSource(e.target.value as ActionSource)}
                    disabled={recording?.recording}
                    className="rounded-md border border-white/10 bg-black/30 px-2 py-1.5 text-[11px] text-white disabled:opacity-50"
                  >
                    <option value="action_echo">action_echo</option>
                    <option value="gui_capture">gui_capture</option>
                    <option value="state_delta">state_delta</option>
                  </select>
                </label>
              </div>
              <p className="text-xs leading-relaxed text-muted">
                状态来自 RME status，图像来自 camera channel，action 优先捕获 GUI 下发的 joint_targets。
              </p>
              <div className="flex gap-2">
                <Button size="sm" disabled={busy || !canControl || recording?.recording} onClick={() => void startRecording()}>
                  <Play className="h-3.5 w-3.5" /> 开始录制
                </Button>
                <Button size="sm" variant="outline" disabled={busy || !recording?.recording} onClick={() => void stopRecording()}>
                  <CircleStop className="h-3.5 w-3.5" /> 停止
                </Button>
              </div>
              {recording && (
                <div className="rounded-md bg-black/20 p-2 text-[11px] text-muted">
                  状态：{recording.recording ? "录制中" : "空闲"} · 帧数 {recording.frames} · 数据集 {recording.dataset_name}
                </div>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>急停</CardTitle></CardHeader>
            <CardContent className="flex flex-col gap-2">
              <Button variant="danger" className="w-full" disabled={busy || status.estopped} onClick={() => setEstopOpen(true)}>
                <Siren className="h-4 w-4" />
                {status.estopped ? "急停已生效" : "触发急停"}
              </Button>
              {status.estopped && (
                <Button variant="outline" className="w-full" disabled={busy} onClick={() => void clearEstop()}>
                  解除急停（需现场确认安全）
                </Button>
              )}
              <p className="text-[10px] text-muted">owner: {getOwnerId()}</p>
            </CardContent>
          </Card>
        </div>
      </div>

      <Dialog open={estopOpen} onOpenChange={setEstopOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>确认触发急停？</DialogTitle>
            <DialogDescription>
              急停命令经 ControlGate 直接放行到 /rme/estop，立即置位急停状态，所有控制命令将被阻断；需现场确认安全后手动解除。
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setEstopOpen(false)}>取消</Button>
            <Button variant="danger" disabled={busy} onClick={() => void confirmEstop()}>确认急停</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
