import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Film, Image as ImageIcon, Info, Activity, RefreshCw, AlertCircle, Upload, Pencil, Download } from "lucide-react";
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Button } from "@/components/ui/button";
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
import { api } from "@/lib/apiClient";
import type { DatasetInfo, EpisodeInfo, TaskInfo } from "@/lib/types";

interface MotionData {
  dataset: string;
  episode_index: number;
  joint_names: string[];
  frame_count: number;
  values: number[][];
}

const jointPalette = ["#06B6D4", "#A78BFA", "#F59E0B", "#34D399", "#F472B6", "#60A5FA"];

const selectClass =
  "flex h-9 w-full rounded-md border border-white/10 bg-black/30 px-2 text-sm text-white outline-none focus:border-accent/60";

type DimensionTemplate = "arm20" | "full" | "dual";

const dimensionTemplates: { key: DimensionTemplate; label: string }[] = [
  { key: "arm20", label: "右臂7 + 右手13（20d）" },
  { key: "full", label: "全量通道" },
  { key: "dual", label: "双臂通道" },
];

const API_PENDING_TEXT = "T-011 接口契约尚未挂载，提交暂不可用；当前仅提供 UI 骨架。";

function templateIndices(key: DimensionTemplate, info: DatasetInfo | null): number[] {
  const total = Math.max(0, info?.observation_dim ?? 0);
  if (key === "arm20") return Array.from({ length: Math.min(20, total) }, (_, index) => index);
  if (key === "full") return Array.from({ length: total }, (_, index) => index);
  const names = info?.joint_names ?? [];
  const dual = names
    .map((name, index) => (/left|right|(^|_)l($|_)|(^|_)r($|_)/i.test(name) ? index : -1))
    .filter((index) => index >= 0);
  return dual;
}

export default function Datasets() {
  const [datasets, setDatasets] = useState<DatasetInfo[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [info, setInfo] = useState<DatasetInfo | null>(null);
  const [episodes, setEpisodes] = useState<EpisodeInfo[]>([]);
  const [activeEpisode, setActiveEpisode] = useState<number | null>(null);
  const [frameIndex, setFrameIndex] = useState(0);
  const [thumbUrl, setThumbUrl] = useState<string | null>(null);
  const [frameUrl, setFrameUrl] = useState<string | null>(null);
  const [motion, setMotion] = useState<MotionData | null>(null);
  const [thumbError, setThumbError] = useState<string | null>(null);
  const [frameError, setFrameError] = useState<string | null>(null);
  const [motionError, setMotionError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [dialog, setDialog] = useState<"import" | "edit" | "export" | null>(null);
  const [sourceType, setSourceType] = useState("local_path");
  const [sourceValue, setSourceValue] = useState("");
  const [targetRepo, setTargetRepo] = useState("");
  const [exportTarget, setExportTarget] = useState("hub_repo");
  const [exportValue, setExportValue] = useState("");
  const [template, setTemplate] = useState<DimensionTemplate>("arm20");
  const [selectedChannels, setSelectedChannels] = useState<number[]>([]);
  const [editTask, setEditTask] = useState<TaskInfo | null>(null);
  const [editSubmitting, setEditSubmitting] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);
  const thumbRef = useRef<string | null>(null);
  const frameRef = useRef<string | null>(null);

  const refresh = useCallback(() => {
    setLoading(true);
    api.get<DatasetInfo[]>("/datasets").then((list) => {
      setDatasets(list);
      setSelected((cur) => (cur && list.some((d) => d.name === cur) ? cur : (list[0]?.name ?? "")));
      setError(null);
    }).catch((e) => setError(`数据集加载失败: ${e.message}`)).finally(() => setLoading(false));
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  useEffect(() => {
    setInfo(null);
    setEpisodes([]);
    if (!selected) return;
    const name = encodeURIComponent(selected);
    api.get<DatasetInfo>(`/datasets/${name}`).then(setInfo).catch((e) => setError(`数据集信息加载失败: ${e.message}`));
    api.get<EpisodeInfo[]>(`/datasets/${name}/episodes`).then((list) => {
      setEpisodes(list);
      setActiveEpisode((cur) => (cur !== null && list.some((e) => e.episode_index === cur) ? cur : null));
    }).catch((e) => setError(`Episode 列表加载失败: ${e.message}`));
  }, [selected]);

  useEffect(() => { setFrameIndex(0); }, [selected, activeEpisode]);

  useEffect(() => {
    if (thumbRef.current) { URL.revokeObjectURL(thumbRef.current); thumbRef.current = null; }
    setThumbUrl(null);
    setThumbError(null);
    if (!selected || activeEpisode === null) return;
    const controller = new AbortController();
    api.getBlob(`/datasets/${encodeURIComponent(selected)}/episodes/${activeEpisode}/thumbnail`, controller.signal)
      .then((blob) => {
        if (controller.signal.aborted) return;
        const url = URL.createObjectURL(blob);
        thumbRef.current = url;
        setThumbUrl(url);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setThumbError(e.message || "缩略图解码失败");
      });
    return () => {
      controller.abort();
      if (thumbRef.current) { URL.revokeObjectURL(thumbRef.current); thumbRef.current = null; }
    };
  }, [selected, activeEpisode]);

  useEffect(() => {
    if (frameRef.current) { URL.revokeObjectURL(frameRef.current); frameRef.current = null; }
    setFrameUrl(null);
    setFrameError(null);
    if (!selected || activeEpisode === null) return;
    const controller = new AbortController();
    api.getBlob(`/datasets/${encodeURIComponent(selected)}/episodes/${activeEpisode}/frame/${frameIndex}`, controller.signal)
      .then((blob) => {
        if (controller.signal.aborted) return;
        const url = URL.createObjectURL(blob);
        frameRef.current = url;
        setFrameUrl(url);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setFrameError(e.message || "视频帧解码失败");
      });
    return () => {
      controller.abort();
      if (frameRef.current) { URL.revokeObjectURL(frameRef.current); frameRef.current = null; }
    };
  }, [selected, activeEpisode, frameIndex]);

  useEffect(() => {
    setMotion(null);
    setMotionError(null);
    if (!selected || activeEpisode === null) return;
    const controller = new AbortController();
    api.get<MotionData>(`/datasets/${encodeURIComponent(selected)}/episodes/${activeEpisode}/motion`, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setMotion(data);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setMotionError(e.message || "轨迹加载失败");
      });
    return () => controller.abort();
  }, [selected, activeEpisode]);

  const currentEpisode = episodes.find((e) => e.episode_index === activeEpisode) ?? null;

  const channels = useMemo(() => {
    const names = info?.joint_names ?? [];
    const total = Math.max(0, info?.observation_dim ?? 0);
    return Array.from({ length: total }, (_, index) => names[index] || `通道 ${index}`);
  }, [info]);

  useEffect(() => {
    if (info) setSelectedChannels(templateIndices(template, info));
  }, [info, template]);

  const chartData = useMemo(() => {
    if (!motion?.values?.length) return [];
    return motion.values.map((row, index) => {
      const point: Record<string, number> = { frame: index };
      row.forEach((value, joint) => { point[`j${joint}`] = value; });
      return point;
    });
  }, [motion]);

  const jointLabels = useMemo(() => {
    if (motion?.joint_names?.length) return motion.joint_names;
    return motion?.values?.[0]?.map((_, index) => `关节 ${index + 1}`) ?? [];
  }, [motion]);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-[28px] font-semibold text-white">数据集浏览</h1>
          <p className="mt-1 text-sm text-muted">
            直接读取 LeRobot v3 meta/info.json；episode 缩略图、帧与关节轨迹来自真实数据。
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={() => setDialog("import")} title="导入 v3 数据集">
            <Upload className="h-3.5 w-3.5" /> 导入
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => { setEditTask(null); setEditError(null); setEditSubmitting(false); setDialog("edit"); }}
            disabled={!info}
            title={info ? "编辑当前数据集" : "请先选择数据集"}
          >
            <Pencil className="h-3.5 w-3.5" /> 编辑
          </Button>
          <Button size="sm" variant="outline" onClick={() => setDialog("export")} disabled={!info} title={info ? "导出当前数据集" : "请先选择数据集"}>
            <Download className="h-3.5 w-3.5" /> 导出
          </Button>
          <Button size="sm" variant="outline" onClick={refresh} disabled={loading}>
            <RefreshCw className="h-3.5 w-3.5" /> 刷新
          </Button>
        </div>
      </div>

      {error && (
        <div className="flex gap-2 rounded-md border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" /> {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[280px_minmax(0,1fr)]">
        <Card className="h-fit">
          <CardHeader><CardTitle>数据集</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            {loading ? (
              <p className="text-xs text-muted">加载中…</p>
            ) : datasets.length === 0 ? (
              <div className="rounded-md border border-dashed border-white/10 p-4 text-center text-[11px] text-muted">
                暂无数据集。请在仿真管理页采集轨迹并转换后刷新。
              </div>
            ) : (
              datasets.map((d) => (
                <button
                  key={d.name}
                  type="button"
                  onClick={() => { setSelected(d.name); setActiveEpisode(null); }}
                  className={`w-full rounded-md border p-3 text-left transition-colors ${
                    selected === d.name ? "border-accent/40 bg-accent/10" : "border-white/10 bg-white/[0.02] hover:bg-white/5"
                  }`}
                >
                  <p className={`truncate text-xs font-medium ${selected === d.name ? "text-cyan-200" : "text-white"}`}>{d.name}</p>
                  <p className="mt-1 text-[10px] text-muted">{d.codebase_version} · {d.fps}fps · {d.total_episodes} episodes</p>
                </button>
              ))
            )}
            {info && (
              <div className="rounded-md bg-black/20 p-3 text-xs text-muted">
                <p>episode {info.total_episodes} 条</p>
                <p className="mt-1">frame {info.total_frames.toLocaleString("zh-CN")} 帧</p>
                <p className="mt-1">action {info.action_dim} 维 · observation {info.observation_dim} 维</p>
                <p className="mt-1 break-all">路径 {info.path}</p>
              </div>
            )}
          </CardContent>
        </Card>

        <div className="flex flex-col gap-4">
          <Card>
            <CardHeader><CardTitle>Episode 时间轴</CardTitle></CardHeader>
            <CardContent>
              {episodes.length === 0 ? (
                <div className="rounded-md border border-dashed border-white/10 p-4 text-center text-[11px] text-muted">
                  {selected ? "该数据集暂无 episode" : "请选择数据集"}
                </div>
              ) : (
                <div className="grid grid-cols-8 gap-1.5 sm:grid-cols-12 lg:grid-cols-16">
                  {episodes.map((ep) => (
                    <button
                      key={ep.episode_index}
                      type="button"
                      onClick={() => { setActiveEpisode(ep.episode_index); setFrameIndex(0); }}
                      title={`Episode ${ep.episode_index.toString().padStart(3, "0")} · ${ep.num_frames} 帧 · ${ep.duration_sec.toFixed(1)}s`}
                      className={`aspect-square rounded-sm border text-[9px] transition-transform hover:scale-110 ${
                        activeEpisode === ep.episode_index
                          ? "border-accent bg-accent/25 text-white"
                          : "border-white/10 bg-gradient-to-br from-primary/40 to-accent/20 text-white/80"
                      }`}
                    >
                      {ep.episode_index.toString().padStart(2, "0")}
                    </button>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <Card>
              <CardHeader><CardTitle className="flex items-center gap-2"><Film className="h-4 w-4 text-accent" />视频帧</CardTitle></CardHeader>
              <CardContent>
                {currentEpisode && (
                  <div className="mb-2 flex items-center gap-2 text-[11px] text-muted">
                    <span>帧序号</span>
                    <Input
                      type="number"
                      min={0}
                      max={Math.max(0, currentEpisode.num_frames - 1)}
                      value={frameIndex}
                      onChange={(e) => setFrameIndex(Math.max(0, Number(e.target.value) || 0))}
                      className="h-7 w-20"
                    />
                    <span>/ {Math.max(0, currentEpisode.num_frames - 1)}</span>
                  </div>
                )}
                <div className="flex aspect-video items-center justify-center overflow-hidden rounded-md border border-white/10 bg-black/30">
                  {frameUrl ? (
                    <img src={frameUrl} alt={`episode ${activeEpisode} 帧 ${frameIndex}`} className="h-full w-full object-contain" />
                  ) : (
                    <Badge variant="muted">
                      {activeEpisode === null
                        ? "选择 episode 查看帧"
                        : frameError
                          ? `帧解码失败：${frameError}`
                          : "正在加载视频帧…"}
                    </Badge>
                  )}
                </div>
                <p className="mt-2 text-[11px] leading-relaxed text-muted">
                  {currentEpisode ? `${currentEpisode.num_frames} 帧 · ${currentEpisode.duration_sec.toFixed(1)}s` : (info?.cameras.join(" · ") || "—")}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle className="flex items-center gap-2"><ImageIcon className="h-4 w-4 text-accent" />缩略图</CardTitle></CardHeader>
              <CardContent>
                <div className="flex aspect-video items-center justify-center overflow-hidden rounded-md border border-white/10 bg-black/30">
                  {thumbUrl ? (
                    <img src={thumbUrl} alt={`episode ${activeEpisode} 缩略图`} className="h-full w-full object-contain" />
                  ) : (
                    <Badge variant="muted">
                      {activeEpisode === null
                        ? "选择 episode 查看缩略图"
                        : thumbError
                          ? `缩略图解码失败：${thumbError}`
                          : "正在加载缩略图…"}
                    </Badge>
                  )}
                </div>
                <p className="mt-2 text-[11px] leading-relaxed text-muted">缩略图通过 Range 请求定位，LRU 缓存。</p>
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle className="flex items-center gap-2"><Activity className="h-4 w-4 text-accent" />关节轨迹</CardTitle></CardHeader>
              <CardContent>
                <div className="h-[150px] w-full">
                  {chartData.length > 0 && motion ? (
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={chartData}>
                        <XAxis dataKey="frame" stroke="#6B7280" fontSize={9} />
                        <YAxis stroke="#6B7280" fontSize={9} />
                        <Tooltip contentStyle={{ background: "#111827", border: "1px solid #334155" }} />
                        {jointLabels.slice(0, 6).map((name, index) => (
                          <Line
                            key={`j${index}`}
                            type="monotone"
                            dataKey={`j${index}`}
                            name={name}
                            stroke={jointPalette[index % jointPalette.length]}
                            strokeWidth={1.5}
                            dot={false}
                          />
                        ))}
                      </LineChart>
                    </ResponsiveContainer>
                  ) : (
                    <div className="flex h-full items-center justify-center rounded-md border border-dashed border-white/10 text-center text-[11px] text-muted">
                      {activeEpisode === null
                        ? "选择 episode 查看轨迹"
                        : motionError
                          ? `轨迹加载失败：${motionError}`
                          : "该 episode 暂无轨迹数据"}
                    </div>
                  )}
                </div>
                <p className="mt-2 text-[11px] leading-relaxed text-muted">
                  observation.state 真实采样 · {motion?.frame_count ?? 0} 帧
                </p>
              </CardContent>
            </Card>
          </div>
          <Card>
            <CardHeader><CardTitle className="flex items-center gap-2"><Info className="h-4 w-4 text-accent" />数据信息</CardTitle></CardHeader>
            <CardContent className="grid grid-cols-2 gap-2 text-xs text-gray-300 sm:grid-cols-4">
              {info ? (
                <>
                  <p>codebase_version: {info.codebase_version}</p>
                  <p>fps: {info.fps}</p>
                  <p>robot_type: {info.robot_type}</p>
                  <p>splits.train: 0:{info.total_episodes}</p>
                </>
              ) : <p className="col-span-4 text-muted">选择数据集后显示元信息</p>}
            </CardContent>
          </Card>
        </div>
      </div>

      <Dialog open={dialog === "import"} onOpenChange={(open) => { if (!open) setDialog(null); }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>导入 v3 数据集</DialogTitle>
            <DialogDescription>{API_PENDING_TEXT}</DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-3">
            <label className="flex flex-col gap-1 text-xs text-muted">
              来源类型
              <select value={sourceType} onChange={(event) => setSourceType(event.target.value)} className={selectClass}>
                <option value="local_path">本地 v3 目录</option>
                <option value="hub_repo">HF Hub repo_id</option>
              </select>
            </label>
            <label className="flex flex-col gap-1 text-xs text-muted">
              来源
              <Input value={sourceValue} onChange={(event) => setSourceValue(event.target.value)} placeholder="/thinker_il/dataset/..." />
            </label>
            <label className="flex flex-col gap-1 text-xs text-muted">
              目标 repo_id
              <Input value={targetRepo} onChange={(event) => setTargetRepo(event.target.value)} placeholder="tienkung_dex_sim_pick_apple" />
            </label>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDialog(null)}>关闭</Button>
            <Button disabled title={API_PENDING_TEXT}>提交导入</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={dialog === "edit"} onOpenChange={(open) => { if (!open) setDialog(null); }}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>编辑数据集 / 维度裁剪</DialogTitle>
            <DialogDescription>{API_PENDING_TEXT} 通道来自当前数据集的 observation.state。</DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-3">
            <label className="flex flex-col gap-1 text-xs text-muted">
              预设配置模板
              <select value={template} onChange={(event) => setTemplate(event.target.value as DimensionTemplate)} className={selectClass}>
                {dimensionTemplates.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
              </select>
            </label>
            <div className="flex flex-col gap-2 rounded-md border border-white/10 bg-black/20 p-3">
              <span className="meta-label">自由多选通道</span>
              {channels.length === 0 ? (
                <p className="text-[11px] text-muted">当前数据集未提供关节通道名，等待 DatasetInfo.joint_names。</p>
              ) : (
                <div className="grid max-h-48 grid-cols-2 gap-1.5 overflow-auto sm:grid-cols-3">
                  {channels.map((name, index) => (
                    <label key={`${name}-${index}`} className="flex items-center gap-2 text-[11px] text-gray-300">
                      <input
                        type="checkbox"
                        checked={selectedChannels.includes(index)}
                        onChange={(event) => setSelectedChannels((current) => event.target.checked
                          ? [...current, index].sort((a, b) => a - b)
                          : current.filter((value) => value !== index))}
                      />
                      <span className="truncate">{name}</span>
                    </label>
                  ))}
                </div>
              )}
            </div>
            <div className="rounded-md bg-accent/5 px-3 py-2 text-xs text-cyan-200">
              实时预览：state / action 各 {selectedChannels.length} 维 · 输出 {targetRepo || "未命名"}
            </div>
            <label className="flex flex-col gap-1 text-xs text-muted">
              输出 repo_id
              <Input value={targetRepo} onChange={(event) => setTargetRepo(event.target.value)} placeholder="新数据集名称（源数据集不变）" />
            </label>
            <div className="rounded-md border border-white/10 bg-black/20 p-3 text-xs">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-muted">编辑任务进度</span>
                <span
                  className={
                    editError || editTask?.state === "failed"
                      ? "text-red-300"
                      : editTask?.state === "succeeded"
                        ? "text-emerald-300"
                        : "font-mono text-cyan-200"
                  }
                >
                  {editError
                    ? "提交失败"
                    : editTask?.state === "failed"
                      ? "任务失败"
                      : editTask?.state === "succeeded"
                        ? "完成"
                        : editSubmitting
                          ? "提交中…"
                          : `${Math.round((editTask?.progress ?? 0) * 100)}%`}
                </span>
              </div>
              {editError ? (
                <p className="break-all text-red-300">{editError}</p>
              ) : editTask?.state === "failed" ? (
                <p className="break-all text-red-300">{editTask.error || "未知错误"}</p>
              ) : editTask ? (
                <>
                  <Progress value={Math.max(0, Math.min(100, (editTask.progress ?? 0) * 100))} />
                  <p className="mt-2 text-muted">
                    {editTask.stage || "处理中"}
                    {editTask.counters ? ` · ${editTask.counters.done}/${editTask.counters.total}` : ""}
                  </p>
                  {editTask.state === "succeeded" && (
                    <p className="mt-1 break-all text-emerald-300">
                      产物：{editTask.artifacts.dataset || editTask.artifacts.output_dir || "--"}
                    </p>
                  )}
                </>
              ) : (
                <p className="text-[11px] leading-relaxed text-muted">
                  提交后在此展示异步任务的阶段、百分比与产物路径；进度数据来自编辑任务状态（轮询或
                  WS topic 待 T-011 契约挂载）。
                </p>
              )}
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDialog(null)}>关闭</Button>
            <Button disabled={selectedChannels.length === 0 || editSubmitting} title={API_PENDING_TEXT}>提交编辑</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={dialog === "export"} onOpenChange={(open) => { if (!open) setDialog(null); }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>导出 v3 数据集</DialogTitle>
            <DialogDescription>{API_PENDING_TEXT} 平台仅导出 LeRobot v3。</DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-3">
            <label className="flex flex-col gap-1 text-xs text-muted">
              目标
              <select value={exportTarget} onChange={(event) => setExportTarget(event.target.value)} className={selectClass}>
                <option value="hub_repo">HF Hub repo_id</option>
                <option value="local_path">本地 v3 目录</option>
              </select>
            </label>
            <label className="flex flex-col gap-1 text-xs text-muted">
              目的地
              <Input value={exportValue} onChange={(event) => setExportValue(event.target.value)} placeholder="repo_id 或本地目录" />
            </label>
            <p className="text-[11px] text-muted">当前数据集：{selected || "--"}</p>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDialog(null)}>关闭</Button>
            <Button disabled title={API_PENDING_TEXT}>提交导出</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
