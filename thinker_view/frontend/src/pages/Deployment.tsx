import { useCallback, useEffect, useState } from "react";
import { Rocket, ShieldAlert, RefreshCw, Square, AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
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
import type { CheckpointInfo, JobInfo, RuntimeStatus } from "@/lib/types";

interface PolicyOption {
  ref: string;
  label: string;
  source: string;
}

type DeployMode = "rollout" | "inference_server";

const runtimeLabel: Record<string, string> = {
  starting: "启动中",
  running: "运行中",
  succeeded: "已完成",
  stopped: "已停止",
  failed: "失败",
};

function optionalPositiveInt(value: string, label: string): number | undefined {
  if (!value.trim()) return undefined;
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed <= 0) throw new Error(`${label}必须为正整数`);
  return parsed;
}

function normalizeCheckpoints(values: Array<string | CheckpointInfo>, job: JobInfo): CheckpointInfo[] {
  return values.map((value) => {
    if (typeof value !== "string") return value;
    return {
      name: value,
      path: `${job.output_dir.replace(/\/$/, "")}/checkpoints/${value}/pretrained_model`,
      step: /^\d+$/.test(value) ? Number(value) : null,
      model: job.output_dir.split("/").filter(Boolean).pop() ?? "",
      job_id: job.job_id,
      dataset: job.dataset,
      updated_at: job.updated_at,
    };
  });
}

export default function Deployment() {
  const { status, lease } = useRobotStatus();
  const canDeploy = Boolean(status.connected && lease?.can_control && !status.estopped);
  const [policies, setPolicies] = useState<PolicyOption[]>([]);
  const [policy, setPolicy] = useState("");
  const [runtimes, setRuntimes] = useState<RuntimeStatus[]>([]);
  const [logs, setLogs] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [durationSec, setDurationSec] = useState("");
  const [inferenceFps, setInferenceFps] = useState("");
  const [confirmMode, setConfirmMode] = useState<DeployMode | null>(null);

  const refreshPolicies = useCallback(() => {
    api.get<JobInfo[]>("/jobs").then(async (jobs) => {
      const groups = await Promise.all(
        jobs.filter((job) => job.state === "succeeded").map(async (job) => {
          try {
            const values = await api.get<Array<string | CheckpointInfo>>(`/jobs/${job.job_id}/checkpoints`);
            return normalizeCheckpoints(values, job).map((checkpoint) => ({
              ref: checkpoint.path,
              label: `${job.dataset} · ${checkpoint.name}`,
              source: job.job_id,
            }));
          } catch {
            return [];
          }
        }),
      );
      const options = groups.flat();
      setPolicies(options);
      setPolicy((cur) => (cur && options.some((o) => o.ref === cur) ? cur : (options[0]?.ref ?? "")));
    }).catch((e) => setError(`策略列表加载失败: ${e.message}`));
  }, []);

  const refreshRuntimes = useCallback(() => {
    api.get<RuntimeStatus[]>("/inference").then(setRuntimes).catch((e) => setError(`运行实例加载失败: ${e.message}`));
  }, []);

  useEffect(() => {
    refreshPolicies();
    refreshRuntimes();
    const timer = setInterval(refreshRuntimes, 5000);
    return () => clearInterval(timer);
  }, [refreshPolicies, refreshRuntimes]);

  const active = runtimes.find((r) => r.state === "running" || r.state === "starting") ?? runtimes[0] ?? null;
  const activeId = active?.runtime_id ?? null;

  useEffect(() => {
    if (!activeId) { setLogs([]); return; }
    api.get<string[]>(`/inference/${activeId}/logs?limit=200`).then(setLogs).catch(() => setLogs([]));
  }, [activeId]);

  const requestStart = (mode: DeployMode) => {
    if (!policy) { setError("请先选择一个 checkpoint 策略"); return; }
    if (!canDeploy) { setError("需要先获得部署租约，且急停未生效"); return; }
    setError(null);
    setConfirmMode(mode);
  };

  const start = async (mode: DeployMode) => {
    if (!policy || !canDeploy) return;
    let duration: number | undefined;
    let fps: number | undefined;
    try {
      duration = optionalPositiveInt(durationSec, "持续秒数");
      fps = optionalPositiveInt(inferenceFps, "推理帧率");
    } catch (e) {
      setError((e as Error).message);
      return;
    }
    setBusy(true); setError(null);
    try {
      await api.post<RuntimeStatus>("/inference/start", {
        robot_id: status.robot_id,
        policy_ref: policy,
        mode,
        duration_sec: duration,
        fps,
      });
      setLogs([]);
      refreshRuntimes();
    } catch (e) {
      setError(`部署启动失败: ${(e as Error).message}`);
    } finally { setBusy(false); }
  };

  const confirmStart = () => {
    const mode = confirmMode;
    setConfirmMode(null);
    if (mode) void start(mode);
  };

  const stop = async () => {
    if (!activeId) return;
    setBusy(true);
    try { await api.post(`/inference/${activeId}/stop`, {}); refreshRuntimes(); }
    catch (e) { setError(`停止失败: ${(e as Error).message}`); }
    finally { setBusy(false); }
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-[28px] font-semibold text-white">部署推理</h1>
          <p className="mt-1 text-sm text-muted">
            所有真机 I/O 经 ControlGate 与 RME，策略进程不直接访问串口、相机或 UDP。策略来自真实训练 checkpoint。
          </p>
        </div>
        <Button size="sm" variant="outline" onClick={refreshPolicies}>
          <RefreshCw className="h-3.5 w-3.5" /> 刷新策略
        </Button>
      </div>

      {error && (
        <div className="flex gap-2 rounded-md border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" /> {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
        <Card>
          <CardHeader><CardTitle>策略与运行模式</CardTitle></CardHeader>
          <CardContent className="flex flex-col gap-3">
            <div className="grid grid-cols-2 gap-2">
              <label className="flex flex-col gap-1 text-xs text-muted">
                持续秒数（可选）
                <Input type="number" min={1} value={durationSec} onChange={(e) => setDurationSec(e.target.value)} className="text-[11px]" />
              </label>
              <label className="flex flex-col gap-1 text-xs text-muted">
                推理帧率（可选）
                <Input type="number" min={1} value={inferenceFps} onChange={(e) => setInferenceFps(e.target.value)} className="text-[11px]" />
              </label>
            </div>
            <Tabs defaultValue="rollout">
              <TabsList>
                <TabsTrigger value="rollout">一次性 rollout</TabsTrigger>
                <TabsTrigger value="server">常驻推理</TabsTrigger>
              </TabsList>
              <TabsContent value="rollout" className="flex flex-col gap-3">
                <p className="text-xs text-muted">仅列出训练成功并产出 checkpoint 的任务；启动后由 RmeRobotDevice 读写设备。</p>
                <div className="flex flex-col gap-1">
                  {policies.length === 0 ? (
                    <div className="rounded-md border border-dashed border-white/10 p-4 text-center text-[11px] text-muted">
                      暂无可用策略。请先在训练中心完成训练并产出 checkpoint，然后刷新。
                    </div>
                  ) : (
                    policies.map((item) => (
                      <button
                        key={item.ref}
                        type="button"
                        onClick={() => setPolicy(item.ref)}
                        className={`truncate rounded-md border px-3 py-2 text-left text-[11px] transition-colors ${
                          policy === item.ref
                            ? "border-accent/50 bg-accent/10 text-cyan-200"
                            : "border-white/10 bg-white/[0.02] text-muted hover:bg-white/5"
                        }`}
                        title={item.ref}
                      >
                        {item.label}
                      </button>
                    ))
                  )}
                </div>
                <div className="flex gap-2">
                  <Button disabled={busy || !policy || !canDeploy} onClick={() => requestStart("rollout")}>
                    <Rocket className="h-4 w-4" />
                    启动 rollout
                  </Button>
                </div>
              </TabsContent>
              <TabsContent value="server">
                <p className="text-xs leading-relaxed text-muted">
                  常驻推理服务复用 inference_server.sh；启动前由后端执行 preflight 检查 ControlGate、lease、estop 与 profile。
                </p>
                <Button className="mt-3" disabled={busy || !policy || !canDeploy} onClick={() => requestStart("inference_server")}>
                  启动常驻推理
                </Button>
              </TabsContent>
            </Tabs>
          </CardContent>
        </Card>
        <div className="flex flex-col gap-4">
          <Card>
            <CardHeader><CardTitle>运行状态</CardTitle></CardHeader>
            <CardContent className="flex flex-col gap-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-muted">运行实例</span>
                <Badge variant={active ? "accent" : "muted"}>{active ? 1 : 0} 个</Badge>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-muted">实例状态</span>
                <span className="font-mono text-cyan-300">{active ? (runtimeLabel[active.state] ?? active.state) : "--"}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-muted">目标机器人</span>
                <span className="font-mono text-cyan-300">{status.robot_id}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-muted">租约</span>
                <Badge variant={canDeploy ? "success" : "danger"}>{canDeploy ? "可占用" : "不可用"}</Badge>
              </div>
              {active && (
                <Button size="sm" variant="outline" disabled={busy} onClick={() => void stop()}>
                  <Square className="h-3 w-3" /> 停止推理
                </Button>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>推理日志</CardTitle></CardHeader>
            <CardContent className="min-h-[100px] max-h-[180px] overflow-auto rounded-md bg-black/30 p-3 font-mono text-[10px] leading-relaxed text-green-300">
              {logs.length ? logs.join("\n") : "[empty] 暂无推理日志"}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>安全提示</CardTitle></CardHeader>
            <CardContent className="flex gap-2 text-xs leading-relaxed text-amber-300">
              <ShieldAlert className="h-4 w-4 shrink-0" />
              {status.connected
                ? "部署期间 RME 遥操作控制消息将被 ControlGate 过滤，estop 始终放行。"
                : "RME station 未连接，部署前请确认目标环境与运行模式（仿真可用 sim 租约）。"}
            </CardContent>
          </Card>
        </div>
      </div>

      <Dialog open={confirmMode !== null} onOpenChange={(open) => { if (!open) setConfirmMode(null); }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>确认启动部署？</DialogTitle>
            <DialogDescription>
              将以策略 {policy || "—"} 启动 {confirmMode === "rollout" ? "一次性 rollout" : "常驻推理"}。
              请确认当前目标为预期环境，急停始终可用。
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirmMode(null)}>取消</Button>
            <Button disabled={busy} onClick={confirmStart}>确认启动</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
