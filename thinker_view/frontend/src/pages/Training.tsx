import { useCallback, useEffect, useRef, useState } from "react";
import { Play, Square, RefreshCw, AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
import { api, subscribe } from "@/lib/apiClient";
import type {
  CheckpointInfo,
  DatasetInfo,
  JobInfo,
  JobMetrics,
  JobState,
  TrainingConfig,
} from "@/lib/types";

type JobEvent = {
  type: "log" | "metrics" | "job" | "progress";
  task_id?: string;
  job_id?: string;
  ts?: string | number;
  line?: string;
  step?: number;
  loss?: number | null;
  learning_rate?: number | null;
  grad_norm?: number | null;
  state?: JobState;
  stage?: string;
};

const stateLabel: Record<string, string> = {
  queued: "排队中",
  running: "训练中",
  succeeded: "已完成",
  failed: "失败",
  stopped: "已停止",
};

function parsePositiveInt(value: string, label: string): number {
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed <= 0) {
    throw new Error(`${label}必须为正整数`);
  }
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

export default function Training() {
  const [datasets, setDatasets] = useState<DatasetInfo[]>([]);
  const [dataset, setDataset] = useState("");
  const [configs, setConfigs] = useState<TrainingConfig[]>([]);
  const [configPath, setConfigPath] = useState("");
  const [steps, setSteps] = useState("20000");
  const [saveFreq, setSaveFreq] = useState("5000");
  const [jobs, setJobs] = useState<JobInfo[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [logs, setLogs] = useState<string[]>([]);
  const [metrics, setMetrics] = useState<JobMetrics[]>([]);
  const [checkpoints, setCheckpoints] = useState<CheckpointInfo[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const logsRef = useRef<HTMLDivElement>(null);
  const seenEventsRef = useRef<Set<string>>(new Set());
  const jobsRef = useRef<JobInfo[]>([]);

  useEffect(() => { jobsRef.current = jobs; }, [jobs]);

  const refreshJobs = useCallback(() => {
    api.get<JobInfo[]>("/jobs").then((list) => {
      setJobs(list);
      setActiveId((cur) => cur && list.some((j) => j.job_id === cur) ? cur : (list[0]?.job_id ?? null));
    }).catch((e) => setError(`任务列表加载失败: ${e.message}`));
  }, []);

  useEffect(() => {
    api.get<DatasetInfo[]>("/datasets").then((list) => {
      setDatasets(list);
      setDataset((cur) => cur || list[0]?.name || "");
    }).catch((e) => setError(`数据集加载失败: ${e.message}`));
    api.get<TrainingConfig[]>("/training/configs").then((list) => {
      setConfigs(list);
      const simConfig = list.find((item) => item.target === "sim") ?? list[0];
      setConfigPath((cur) => cur || simConfig?.path || "");
      if (simConfig?.steps_default) setSteps(String(simConfig.steps_default));
    }).catch(() => setConfigs([]));
    refreshJobs();
    const timer = setInterval(refreshJobs, 5000);
    return () => clearInterval(timer);
  }, [refreshJobs]);

  useEffect(() => {
    seenEventsRef.current.clear();
    if (!activeId) {
      setLogs([]);
      setMetrics([]);
      setCheckpoints([]);
      return;
    }
    let cancelled = false;
    let baselineReady = false;
    setLogs([]);
    setMetrics([]);
    setCheckpoints([]);

    const loadCheckpoints = () => api
      .get<Array<string | CheckpointInfo>>(`/jobs/${activeId}/checkpoints`)
      .then((values) => {
        const job = jobsRef.current.find((item) => item.job_id === activeId);
        if (!cancelled && job) setCheckpoints(normalizeCheckpoints(values, job));
      })
      .catch(() => undefined);

    Promise.all([
      api.get<string[]>(`/jobs/${activeId}/logs?limit=200`),
      api.get<JobMetrics[]>(`/jobs/${activeId}/metrics`),
    ]).then(([lines, points]) => {
      if (cancelled) return;
      setLogs(lines);
      setMetrics(points);
      baselineReady = true;
      void loadCheckpoints();
    }).catch((e) => {
      if (!cancelled) setError(`任务数据加载失败: ${e.message}`);
    });

    const checkpointTimer = setInterval(() => void loadCheckpoints(), 5000);

    const handleEvent = (event: JobEvent) => {
      const id = event.task_id ?? event.job_id;
      if (cancelled || !baselineReady || id !== activeId) return;
      const ts = event.ts === undefined ? "" : String(event.ts);
      const detail = event.type === "log" ? (event.line ?? "")
        : event.type === "metrics" ? `${event.step ?? ""}:${event.loss ?? ""}`
          : `${event.state ?? ""}:${event.stage ?? ""}`;
      const key = `${event.type}:${id}:${ts}:${detail}`;
      if (seenEventsRef.current.has(key)) return;
      seenEventsRef.current.add(key);
      if (seenEventsRef.current.size > 1000) seenEventsRef.current.clear();

      if (event.type === "log" && event.line) {
        setLogs((cur) => [...cur, event.line!].slice(-200));
      } else if (event.type === "metrics" && event.step !== undefined) {
        const point: JobMetrics = {
          job_id: activeId,
          step: event.step,
          loss: event.loss ?? null,
          learning_rate: event.learning_rate ?? null,
          grad_norm: event.grad_norm ?? null,
        };
        setMetrics((cur) => [...cur.filter((m) => m.step !== point.step), point]
          .sort((a, b) => a.step - b.step)
          .slice(-200));
      } else if (event.type === "job" && event.state) {
        setJobs((cur) => cur.map((job) => job.job_id === id
          ? { ...job, state: event.state!, stage: event.stage ?? job.stage }
          : job));
        if (event.state === "succeeded" || event.state === "failed" || event.state === "stopped") {
          void loadCheckpoints();
        }
      }
    };

    const stopTasks = subscribe<JobEvent>(`tasks.${activeId}`, handleEvent);
    const stopJobs = subscribe<JobEvent>(`jobs.${activeId}`, handleEvent);
    return () => {
      cancelled = true;
      clearInterval(checkpointTimer);
      stopTasks();
      stopJobs();
    };
  }, [activeId]);

  useEffect(() => {
    logsRef.current?.scrollTo({ top: logsRef.current.scrollHeight });
  }, [logs]);

  const active = jobs.find((j) => j.job_id === activeId) ?? null;
  const configValid = Number.isInteger(Number(steps)) && Number(steps) > 0
    && Number.isInteger(Number(saveFreq)) && Number(saveFreq) > 0;

  const start = async () => {
    if (!dataset) { setError("请先选择数据集"); return; }
    let parsedSteps: number;
    let parsedSaveFreq: number;
    try {
      parsedSteps = parsePositiveInt(steps, "总步数");
      parsedSaveFreq = parsePositiveInt(saveFreq, "保存间隔");
    } catch (e) {
      setError((e as Error).message);
      return;
    }
    setBusy(true); setError(null);
    try {
      const job = await api.post<JobInfo>("/jobs", {
        dataset,
        config_path: configPath || undefined,
        steps: parsedSteps,
        save_freq: parsedSaveFreq,
      });
      setActiveId(job.job_id);
      setLogs([]); setMetrics([]); setCheckpoints([]);
      seenEventsRef.current.clear();
      refreshJobs();
    } catch (e) {
      setError(`训练启动失败: ${(e as Error).message}`);
    } finally { setBusy(false); }
  };

  const stop = async () => {
    if (!activeId) return;
    setBusy(true);
    try { await api.post(`/jobs/${activeId}/stop`, {}); refreshJobs(); }
    catch (e) { setError(`停止失败: ${(e as Error).message}`); }
    finally { setBusy(false); }
  };

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="text-[28px] font-semibold text-white">训练中心</h1>
        <p className="mt-1 text-sm text-muted">
          复用 LeRobot 训练环境；数据集、配置、日志、指标与 checkpoint 均来自真实任务。
        </p>
      </div>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[320px_minmax(0,1fr)]">
        <Card className="h-fit">
          <CardHeader>
            <CardTitle>训练配置</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            <label className="flex flex-col gap-1 text-xs text-muted">
              数据集
              <select
                value={dataset}
                onChange={(e) => setDataset(e.target.value)}
                className="w-full rounded-md border border-white/10 bg-black/30 px-3 py-2 text-sm text-white"
              >
                <option value="">{datasets.length ? "— 选择数据集 —" : "— 暂无数据集 —"}</option>
                {datasets.map((d) => <option key={d.name} value={d.name}>{d.name}</option>)}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-xs text-muted">
              训练配置
              <select
                value={configPath}
                onChange={(e) => {
                  setConfigPath(e.target.value);
                  const selectedConfig = configs.find((item) => item.path === e.target.value);
                  if (selectedConfig?.steps_default) setSteps(String(selectedConfig.steps_default));
                }}
                className="w-full rounded-md border border-white/10 bg-black/30 px-3 py-2 text-sm text-white"
              >
                <option value="">{configs.length ? "— 使用后端默认配置 —" : "— 配置接口暂不可用 —"}</option>
                {configs.map((c) => (
                  <option key={c.path} value={c.path}>{c.name} · {c.target} · {c.hand_type}</option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-xs text-muted">
              总步数
              <Input type="number" value={steps} onChange={(e) => setSteps(e.target.value)} />
            </label>
            <label className="flex flex-col gap-1 text-xs text-muted">
              保存间隔
              <Input type="number" value={saveFreq} onChange={(e) => setSaveFreq(e.target.value)} />
            </label>
            <div className="flex gap-2">
              <Button size="sm" disabled={busy || !dataset || !configValid} onClick={start}>
                <Play className="h-3.5 w-3.5" />
                启动训练
              </Button>
              <Button size="sm" variant="outline" disabled={busy || !active || active.state !== "running"} onClick={stop}>
                <Square className="h-3 w-3" />
                停止
              </Button>
            </div>
            {error && (
              <div className="flex gap-2 rounded-md border border-red-500/30 bg-red-500/10 p-2 text-[11px] text-red-300">
                <AlertCircle className="h-3.5 w-3.5 shrink-0" /> {error}
              </div>
            )}
            <p className="text-[11px] leading-relaxed text-muted">
              配置来自 /training/configs；未选择时使用后端默认配置。
            </p>
          </CardContent>
        </Card>

        <div className="flex flex-col gap-4">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                任务状态
                {active ? (
                  <Badge variant={active.state === "running" ? "accent" : active.state === "succeeded" ? "success" : "muted"}>
                    {stateLabel[active.state] ?? active.state}
                  </Badge>
                ) : <Badge variant="muted">暂无任务</Badge>}
                <Button variant="ghost" size="sm" className="ml-auto" onClick={refreshJobs} title="刷新">
                  <RefreshCw className="h-3 w-3" />
                </Button>
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs leading-relaxed text-muted">
              {active ? (
                <div className="flex flex-col gap-1">
                  <div>任务 ID：<span className="font-mono text-cyan-300">{active.job_id}</span></div>
                  <div>数据集：{active.dataset}</div>
                  <div>阶段：{active.stage} · 进度 {((Number(active.progress) || 0) * 100).toFixed(0)}%</div>
                  <div>输出：{active.output_dir}</div>
                  {active.error && <div className="text-red-300">错误：{active.error}</div>}
                </div>
              ) : (
                <div className="rounded-md border border-dashed border-white/10 p-4 text-center">
                  尚无训练任务。选择数据集并点击"启动训练"后，任务状态、日志、指标与 checkpoint 将在此显示。
                </div>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Loss 曲线</CardTitle></CardHeader>
            <CardContent>
              <div className="h-[240px] w-full">
                {metrics.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={metrics}>
                      <XAxis dataKey="step" stroke="#6B7280" fontSize={10} />
                      <YAxis stroke="#6B7280" fontSize={10} />
                      <Tooltip contentStyle={{ background: "#111827", border: "1px solid #334155" }} />
                      <Line type="monotone" dataKey="loss" stroke="#06B6D4" strokeWidth={2} dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="flex h-full items-center justify-center rounded-md border border-dashed border-white/10 text-xs text-muted">
                    训练启动后显示真实 loss 数据
                  </div>
                )}
              </div>
            </CardContent>
          </Card>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader><CardTitle>实时日志</CardTitle></CardHeader>
              <CardContent
                ref={logsRef}
                className="min-h-[120px] max-h-[200px] overflow-auto rounded-md bg-black/30 p-3 font-mono text-[10px] leading-relaxed text-green-300"
              >
                {logs.length ? logs.join("\n") : "[empty] 暂无日志"}
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>Checkpoint</CardTitle></CardHeader>
              <CardContent className="flex flex-col gap-1 text-xs text-gray-300">
                {checkpoints.length ? (
                  checkpoints.map((checkpoint) => (
                    <div key={checkpoint.path} className="flex items-center justify-between rounded bg-white/[0.03] px-2 py-1">
                      <span className="font-mono text-cyan-300" title={checkpoint.path}>{checkpoint.name}</span>
                      <Badge variant="success">可用</Badge>
                    </div>
                  ))
                ) : (
                  <div className="rounded-md border border-dashed border-white/10 p-3 text-center text-[11px] text-muted">
                    训练产生 checkpoint 后在此列出
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      </div>
    </div>
  );
}
