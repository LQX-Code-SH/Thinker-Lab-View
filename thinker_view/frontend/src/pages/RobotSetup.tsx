import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Plus, Radio, RefreshCw, Siren } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { AddRobotDialog } from "@/components/robot/AddRobotDialog";
import { RobotConfigDialog } from "@/components/robot/RobotConfigDialog";
import { RmeWorkbenchPanel } from "@/components/robot/RmeWorkbenchPanel";
import { useRmeGatewayConfig } from "@/hooks/useRmeGatewayConfig";
import { useRobotProfiles } from "@/hooks/useRobotProfiles";
import { useRobotRegistry } from "@/hooks/useRobotRegistry";
import { api } from "@/lib/apiClient";
import { rmeCatalogSelection } from "@/lib/rmeCatalog";
import { getOwnerId, profileToRobot } from "@/lib/robotRegistry";
import type {
  GateDecision,
  LeaseInfo,
  RecordStatus,
  RmeCapabilities,
  RmeDevice,
  RobotDeviceConfig,
  RobotStatus,
} from "@/lib/types";

type Notice = { kind: "success" | "error" | "info"; text: string } | null;

const controlCommands = [
  { type: "stop", label: "停止" },
  { type: "enable", label: "使能" },
  { type: "disable", label: "失能" },
  { type: "set_home", label: "回零" },
  { type: "camera_list", label: "相机列表" },
];

function disconnectedStatus(robot?: RobotDeviceConfig | null): RobotStatus {
  return {
    robot_id: robot?.deviceId ?? "unknown",
    connected: false,
    estopped: false,
    lease: "idle",
    lease_owner: null,
    joint_positions: [],
    joint_names: [],
    heartbeat_age_ms: null,
    note: "尚未取得 RME station 状态",
  };
}

function CameraPreview({
  deviceId,
  camera,
  stationUrl,
  active,
}: {
  deviceId: string;
  camera: string;
  stationUrl?: string;
  active: boolean;
}) {
  const [src, setSrc] = useState("");
  const [failed, setFailed] = useState(false);
  const objectUrlRef = useRef<string | null>(null);

  useEffect(() => {
    if (!active) return;
    let cancelled = false;
    let timer: number | undefined;

    const params = new URLSearchParams({ device_id: deviceId, camera });
    if (stationUrl) params.set("station_url", stationUrl);

    const load = async () => {
      try {
        const response = await fetch(`/api/v1/rme/camera/frame?${params.toString()}`, {
          cache: "no-store",
        });
        if (!response.ok) throw new Error(`camera ${response.status}`);
        const blob = await response.blob();
        if (cancelled) return;
        const nextUrl = URL.createObjectURL(blob);
        if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
        objectUrlRef.current = nextUrl;
        setSrc(nextUrl);
        setFailed(false);
      } catch {
        if (!cancelled) setFailed(true);
      } finally {
        if (!cancelled) timer = window.setTimeout(load, 1000);
      }
    };

    void load();
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
      if (objectUrlRef.current) {
        URL.revokeObjectURL(objectUrlRef.current);
        objectUrlRef.current = null;
      }
    };
  }, [active, camera, deviceId, stationUrl]);

  if (!active) {
    return (
      <div className="flex aspect-video flex-col items-center justify-center rounded-md border border-white/10 bg-black/30">
        <span className="text-[11px] text-cyan-300">{camera}</span>
        <span className="mt-1 text-[10px] text-muted">RME 未连接</span>
      </div>
    );
  }

  return (
    <div className="relative flex aspect-video items-center justify-center overflow-hidden rounded-md border border-white/10 bg-black/40">
      {src && (
        <img
          src={src}
          alt={`${camera} camera`}
          className={`h-full w-full object-cover transition-opacity ${failed ? "opacity-0" : "opacity-100"}`}
        />
      )}
      {(failed || !src) && (
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-[11px] text-cyan-300">{camera}</span>
          <span className="mt-1 text-[10px] text-muted">
            {failed ? "相机暂不可用" : "相机加载中"}
          </span>
        </div>
      )}
      <span className="absolute bottom-1 left-1 rounded bg-black/50 px-1.5 py-0.5 text-[10px] text-cyan-200">
        {camera}
      </span>
    </div>
  );
}

export default function RobotSetup() {
  const ownerId = useMemo(() => getOwnerId(), []);
  const { profiles } = useRobotProfiles();
  const { config: gatewayConfig } = useRmeGatewayConfig();
  const { robots, addRobot, updateRobot, removeRobot } = useRobotRegistry();

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [statuses, setStatuses] = useState<Record<string, RobotStatus>>({});
  const [lease, setLease] = useState<LeaseInfo | null>(null);
  const [devices, setDevices] = useState<RmeDevice[]>([]);
  const [services, setServices] = useState<Record<string, boolean> | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [gateResult, setGateResult] = useState<GateDecision | null>(null);

  const [addOpen, setAddOpen] = useState(false);
  const [configOpen, setConfigOpen] = useState(false);
  const [estopConfirm, setEstopConfirm] = useState(false);
  const [selectedCameras, setSelectedCameras] = useState<string[]>([]);
  const [selectedJoints, setSelectedJoints] = useState<string[]>([]);
  const [rmeCapabilities, setRmeCapabilities] = useState<RmeCapabilities | null>(null);
  const [rmeConnected, setRmeConnected] = useState(false);
  const [recordStatus, setRecordStatus] = useState<RecordStatus | null>(null);
  const autoLeaseRef = useRef(false);

  const selected = robots.find((robot) => robot.id === selectedId) ?? robots[0] ?? null;
  const selectedStatus = selected ? statuses[selected.id] ?? disconnectedStatus(selected) : disconnectedStatus();
  const rmeSelection = selected ? rmeCatalogSelection(selected.robotId, selected.handType) : null;
  const leaseRobotId = selected
    ? selected.leaseRobotId || selected.robotId.replace(/_sim$/, "")
    : "";
  const selectedProfile = profiles.find((profile) => profile.robot_id === selected?.profileId);
  const cameraOptions = Object.keys(selectedProfile?.camera_bindings ?? {});
  const jointOptions = selectedProfile?.joint_names ?? [];

  useEffect(() => {
    setSelectedCameras(
      selected?.cameras?.length ? selected.cameras : cameraOptions,
    );
    setSelectedJoints(
      selected?.observationJoints?.length ? selected.observationJoints : jointOptions,
    );
    // robot/profile changes reset the capture defaults
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected?.id, selected?.cameras, selectedProfile?.robot_id]);

  useEffect(() => {
    if (robots.length === 0 && profiles.length > 0) {
      const seeded = profileToRobot(profiles[0]);
      addRobot(seeded);
      setSelectedId(seeded.id);
      return;
    }
    if (selected && selectedId !== selected.id) {
      setSelectedId(selected.id);
    }
  }, [addRobot, profiles, robots.length, selected, selectedId]);

  useEffect(() => {
    setGateResult(null);
  }, [selected]);

  const refreshStatuses = useCallback(async (list: RobotDeviceConfig[]) => {
    const entries = await Promise.all(
      list.map(async (robot) => {
        try {
          const stationQuery = robot.stationUrl
            ? `&station_url=${encodeURIComponent(robot.stationUrl)}`
            : "";
          const status = await api.get<RobotStatus>(
            `/rme/status?robot_id=${encodeURIComponent(robot.deviceId)}${stationQuery}`,
          );
          return [robot.id, status] as const;
        } catch {
          return [robot.id, disconnectedStatus(robot)] as const;
        }
      }),
    );
    setStatuses(Object.fromEntries(entries));
  }, []);

  const refresh = useCallback(async () => {
    if (!selected) {
      return;
    }
    const devicePath = selected.stationUrl
      ? `/rme/devices?station_url=${encodeURIComponent(selected.stationUrl)}`
      : "/rme/devices";
    const [deviceList, serviceMap, leaseInfo] = await Promise.all([
      api.get<RmeDevice[]>(devicePath).catch(() => []),
      api.get<Record<string, boolean>>("/rme/services").catch(() => null),
      api
        .get<LeaseInfo>(`/rme/lease?robot_id=${encodeURIComponent(leaseRobotId)}`)
        .catch(() => null),
    ]);
    setDevices(Array.isArray(deviceList) ? deviceList : []);
    setServices(serviceMap);
    setLease(leaseInfo);
    await refreshStatuses(robots);
  }, [refreshStatuses, robots, selected]);

  useEffect(() => {
    if (selected) {
      void refresh();
    }
  }, [refresh, selected]);

  const execute = useCallback(
    async (key: string, action: () => Promise<void>, successText: string) => {
      setBusy(key);
      setNotice(null);
      try {
        await action();
        setNotice({ kind: "success", text: successText });
      } catch (error) {
        setNotice({ kind: "error", text: error instanceof Error ? error.message : String(error) });
      } finally {
        setBusy(null);
      }
    },
    [],
  );

  const leaseState = lease?.state ?? selectedStatus.lease;
  const estopped = leaseState === "estopped" || selectedStatus.estopped;
  const serviceOnline = Boolean(selectedStatus.connected || rmeConnected);
  const leaseHeld = Boolean(lease?.gate_allowed && lease.owner === ownerId);
  const leaseOwnedByOther = Boolean(
    lease?.owner && lease.owner !== ownerId && ["rme_control", "deploying", "inferencing", "replaying"].includes(lease.state),
  );

  useEffect(() => {
    if (!selected) return;
    let cancelled = false;
    const timer = window.setInterval(async () => {
      try {
        const stationQuery = selected.stationUrl
          ? `&station_url=${encodeURIComponent(selected.stationUrl)}`
          : "";
        const [status, leaseInfo] = await Promise.all([
          api.get<RobotStatus>(
            `/rme/status?robot_id=${encodeURIComponent(selected.deviceId)}${stationQuery}`,
          ),
          api.get<LeaseInfo>(`/rme/lease?robot_id=${encodeURIComponent(leaseRobotId)}`),
        ]);
        if (cancelled) return;
        setStatuses((current) => ({ ...current, [selected.id]: status }));
        setLease(leaseInfo);
      } catch {
        // keep the last known state on transient polling failures
      }
    }, 2500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [leaseRobotId, selected?.deviceId, selected?.id, selected?.stationUrl]);

  useEffect(() => {
    if (!selected || !serviceOnline || estopped || autoLeaseRef.current) return;
    if (lease?.owner === ownerId && lease?.gate_allowed) return;
    if (lease?.state && lease.state !== "idle") return;
    if (lease?.can_control === false) return;
    autoLeaseRef.current = true;
    void api.post<LeaseInfo>("/rme/lease/acquire", {
      robot_id: leaseRobotId,
      owner: ownerId,
      state: "rme_control",
    }).then(() => refresh()).finally(() => {
      autoLeaseRef.current = false;
    });
  }, [
    estopped,
    lease?.can_control,
    lease?.gate_allowed,
    lease?.owner,
    lease?.state,
    leaseRobotId,
    ownerId,
    refresh,
    selected,
    serviceOnline,
  ]);

  useEffect(() => {
    if (!selected || !statuses[selected.id] || !leaseHeld || serviceOnline) return;
    void api.post<LeaseInfo>("/rme/lease/release", {
      robot_id: leaseRobotId,
      owner: ownerId,
    }).then(() => refresh());
  }, [leaseHeld, leaseRobotId, ownerId, refresh, selected, serviceOnline, statuses]);

  useEffect(() => {
    if (!selected || !leaseHeld || !serviceOnline) return;
    const timer = window.setInterval(() => {
      void api.post<LeaseInfo>("/rme/lease/heartbeat", {
        robot_id: leaseRobotId,
        owner: ownerId,
      }).catch(() => undefined);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [leaseHeld, leaseRobotId, ownerId, selected, serviceOnline]);

  function handleAddRobot(robot: RobotDeviceConfig) {
    addRobot(robot);
    setSelectedId(robot.id);
    setNotice({ kind: "success", text: `已添加机器人 ${robot.name}` });
  }

  function handleSaveRobot(robot: RobotDeviceConfig) {
    updateRobot(robot.id, robot);
    setNotice({ kind: "success", text: "机器人配置已保存" });
  }

  function removeSelected() {
    if (!selected) {
      return;
    }
    removeRobot(selected.id);
    setSelectedId(null);
    setNotice({ kind: "info", text: `已移除机器人 ${selected.name}` });
  }

  function acquireLease() {
    if (!selected) {
      return;
    }
    void execute(
      "acquire",
      async () => {
        await api.post<LeaseInfo>("/rme/lease/acquire", {
          robot_id: leaseRobotId,
          owner: ownerId,
          state: "rme_control",
        });
        await refresh();
      },
      "已获取 rme_control 租约",
    );
  }

  function releaseLease() {
    if (!selected) {
      return;
    }
    void execute(
      "release",
      async () => {
        await api.post<LeaseInfo>("/rme/lease/release", {
          robot_id: leaseRobotId,
          owner: ownerId,
        });
        await refresh();
      },
      "已释放控制租约",
    );
  }

  function takeoverLease() {
    if (!selected) {
      return;
    }
    if (!window.confirm("当前控制权由其他客户端持有，确认接管？接管后对方控制命令会被拦截。")) {
      return;
    }
    void execute(
      "takeover",
      async () => {
        await api.post<LeaseInfo>("/rme/lease/takeover", {
          robot_id: leaseRobotId,
          owner: ownerId,
          state: "rme_control",
        });
        await refresh();
      },
      "已接管控制权",
    );
  }

  function toggleEstop() {
    if (!selected) {
      return;
    }
    const enabled = !estopped;
    void execute(
      "estop",
      async () => {
        await api.post<LeaseInfo>("/rme/estop", { robot_id: leaseRobotId, enabled });
        await refresh();
      },
      enabled ? "急停已触发" : "急停已解除",
    );
    setEstopConfirm(false);
  }

  function startRecording() {
    if (!selected) return;
    const datasetName = `${selected.leaseRobotId || selected.robotId}_${new Date().toISOString().slice(0, 19).replace(/[:T]/g, "_")}`;
    void execute(
      "recording-start",
      async () => {
        const status = await api.post<RecordStatus>("/recording/start", {
          robot_id: selected.leaseRobotId || selected.robotId,
          rme_device_id: selected.deviceId,
          dataset_name: datasetName,
          task_name: selected.name,
          fps: selected.capture?.fps ?? 30,
          max_frames: 12000,
          state_source: selected.capture?.stateSource ?? "rme_status",
          action_source: selected.capture?.actionSource ?? "action_echo",
          cameras: selectedCameras,
          state_joints: selectedJoints,
          action_joints: selectedJoints,
          hand_channels: selected.handType ? [selected.handType] : [],
        });
        setRecordStatus(status);
      },
      "录制已开始",
    );
  }

  function stopRecording() {
    void execute(
      "recording-stop",
      async () => {
        setRecordStatus(await api.post<RecordStatus>("/recording/stop", {}));
      },
      "录制已停止",
    );
  }

  function precheck(type: string) {
    if (!selected) {
      return;
    }
    void execute(
      `precheck-${type}`,
      async () => {
        const decision = await api.post<GateDecision>("/rme/control", {
          robot_id: leaseRobotId,
          owner: ownerId,
          message: { type },
        });
        setGateResult(decision);
      },
      "ControlGate 预检完成",
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-[28px] font-semibold text-white">机器人工作流</h1>
          <p className="mt-1 text-sm text-muted">
            先添加并配置机器人，连接 RME station 后会自动获取控制权；冲突时才需要手动接管。
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={serviceOnline ? "success" : "muted"}>
            {serviceOnline ? "RME 在线" : "RME 离线"}
          </Badge>
          <Badge variant={estopped ? "danger" : "success"}>{estopped ? "ESTOP" : "安全"}</Badge>
          <Button size="sm" onClick={() => setAddOpen(true)}>
            <Plus className="h-3.5 w-3.5" />
            添加机器人
          </Button>
        </div>
      </div>

      {notice && (
        <div
          className={
            notice.kind === "error"
              ? "rounded-md border border-danger/30 bg-danger/10 px-4 py-2 text-xs text-red-300"
              : notice.kind === "success"
                ? "rounded-md border border-success/30 bg-success/10 px-4 py-2 text-xs text-green-300"
                : "rounded-md border border-white/10 bg-white/[0.03] px-4 py-2 text-xs text-gray-300"
          }
        >
          {notice.text}
        </div>
      )}

      <Card>
        <CardContent className="flex gap-2 overflow-x-auto py-3">
          {robots.length === 0 && (
            <p className="px-1 text-xs text-muted">尚未添加机器人。点击右上角“添加机器人”开始。</p>
          )}
          {robots.map((robot) => {
            const status = statuses[robot.id] ?? disconnectedStatus(robot);
            const active = robot.id === selected?.id;
            return (
              <button
                key={robot.id}
                type="button"
                onClick={() => {
                  setSelectedId(robot.id);
                  setConfigOpen(true);
                }}
                className={
                  active
                    ? "min-w-[220px] rounded-lg border border-accent/40 bg-accent/10 px-3 py-2 text-left"
                    : "min-w-[220px] rounded-lg border border-white/10 bg-white/[0.02] px-3 py-2 text-left hover:bg-white/[0.05]"
                }
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-[13px] font-medium text-white">{robot.name}</span>
                  <div className="flex shrink-0 gap-1">
                    <Badge variant={robot.target === "real" ? "warning" : "accent"}>
                      {robot.target === "real" ? "真机" : "仿真"}
                    </Badge>
                    <Badge variant={status.connected ? "success" : "muted"}>
                      {status.connected ? "在线" : "离线"}
                    </Badge>
                  </div>
                </div>
                <p className="mt-1 truncate font-mono text-[10px] text-muted">
                  {robot.robotId} · {robot.deviceId}
                </p>
              </button>
            );
          })}
        </CardContent>
      </Card>

      {selected && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/10 bg-white/[0.02] px-3 py-2">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={selected.target === "real" ? "warning" : "accent"}>
              {selected.target === "real" ? "真机 Profile" : "仿真 Profile"}
            </Badge>
            <Badge variant={serviceOnline ? "success" : "muted"}>
              {serviceOnline ? "RME 在线" : "RME 离线"}
            </Badge>
            <Badge variant={estopped ? "danger" : "success"}>{estopped ? "ESTOP" : "安全"}</Badge>
            <Badge variant={estopped ? "danger" : leaseHeld ? "success" : leaseOwnedByOther ? "warning" : "muted"}>
              {estopped ? "控制权锁定" : leaseHeld ? "控制权：本人" : leaseOwnedByOther ? "控制权：他人占用" : "控制权：空闲"}
            </Badge>
            <Badge variant={selectedCameras.length > 0 ? "success" : "muted"}>
              {selectedCameras.length} 路相机
            </Badge>
            <Badge variant="outline">{selectedJoints.length} 采集关节</Badge>
          </div>
          <Button size="sm" variant="ghost" onClick={() => void refresh()} disabled={busy === "refresh"}>
            <RefreshCw className={`h-3.5 w-3.5 ${busy === "refresh" ? "animate-spin" : ""}`} />
            刷新
          </Button>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(420px,1fr)]">
        <div className="flex flex-col gap-4">
          <RmeWorkbenchPanel
            status={selectedStatus}
            canControl={leaseHeld && !estopped}
            deviceId={selected?.deviceId ?? ""}
            stationUrl={gatewayConfig?.station_url}
            model={rmeSelection?.model}
            endEffector={rmeSelection?.endEffector}
            autoSync={false}
            onCapabilities={setRmeCapabilities}
            onConnectionChange={setRmeConnected}
          />

          <Card>
            <CardHeader>
              <CardTitle>控制与安全</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
                <div className="rounded-md bg-white/[0.03] px-3 py-2">
                  <p className="meta-label">控制权</p>
                  <p className={`mt-1 text-xs ${estopped ? "text-red-300" : leaseHeld ? "text-green-300" : leaseOwnedByOther ? "text-amber-300" : "text-gray-200"}`}>
                    {estopped ? "急停锁定" : leaseHeld ? "本人" : leaseOwnedByOther ? "他人占用" : "空闲"}
                  </p>
                </div>
                <div className="rounded-md bg-white/[0.03] px-3 py-2">
                  <p className="meta-label">持有者</p>
                  <p className="mt-1 truncate font-mono text-[10px] text-cyan-300">{lease?.owner ?? "无"}</p>
                </div>
                <div className="rounded-md bg-white/[0.03] px-3 py-2">
                  <p className="meta-label">ControlGate</p>
                  <p className="mt-1 text-xs text-gray-200">{estopped ? "已阻断" : leaseHeld ? "已放行" : "未放行"}</p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {leaseOwnedByOther && (
                  <Button size="sm" variant="outline" onClick={takeoverLease} disabled={busy === "takeover" || estopped}>
                    接管控制
                  </Button>
                )}
                <Button size="sm" variant="danger" onClick={() => setEstopConfirm(true)} disabled={busy === "estop"}>
                  <Siren className="h-3.5 w-3.5" />
                  {estopped ? "解除急停" : "触发急停"}
                </Button>
                <span className="text-[11px] text-muted">
                  连接 RME 后自动获取控制权；断开 RME 后自动释放。
                </span>
              </div>

            </CardContent>
          </Card>
        </div>

        <div className="flex flex-col gap-4">
          <Card>
            <CardHeader>
              <CardTitle>实时画面</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-2">
              {selectedCameras.length === 0 ? (
                <p className="text-xs text-muted">当前 Profile 未配置相机。可在“配置”模式下选择采集相机。</p>
              ) : (
                <div className="grid grid-cols-1 gap-2">
                  {selectedCameras.map((camera) => (
                    <CameraPreview
                      key={camera}
                      deviceId={selected?.deviceId ?? ""}
                      camera={camera}
                      stationUrl={selected?.stationUrl || gatewayConfig?.station_url}
                      active={serviceOnline}
                    />
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>关节遥测</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-2">
              {selectedStatus.joint_names.slice(0, 8).map((joint, index) => {
                const value = selectedStatus.joint_positions[index] ?? 0;
                const width = Math.max(2, Math.min(100, Math.abs(value) * 25));
                return (
                  <div key={joint} className="rounded-md bg-white/[0.03] px-2 py-1.5">
                    <div className="flex items-center justify-between text-[10px]">
                      <span className="truncate text-muted">{joint}</span>
                      <span className="font-mono text-gray-300">{value.toFixed(3)}</span>
                    </div>
                    <div className="mt-1 h-1 overflow-hidden rounded bg-white/10">
                      <div className="h-full bg-accent/70" style={{ width: `${width}%` }} />
                    </div>
                  </div>
                );
              })}
              {selectedStatus.joint_names.length === 0 && (
                <p className="text-xs text-muted">尚未收到关节状态。</p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>数据采集</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-2 text-xs text-muted">
              <div className="grid grid-cols-2 gap-2">
                <div className="rounded-md bg-white/[0.03] px-3 py-2">
                  <p className="meta-label">相机</p>
                  <p className="mt-1 text-sm text-white">{selectedCameras.length}</p>
                </div>
                <div className="rounded-md bg-white/[0.03] px-3 py-2">
                  <p className="meta-label">状态关节</p>
                  <p className="mt-1 text-sm text-white">{selectedJoints.length}</p>
                </div>
              </div>
              <p>手型通道：{selected?.handType || "--"}</p>
              <p>Action 维度：{selected?.actionDim ?? "--"}</p>
              <p>
                录制状态：
                {recordStatus?.recording
                  ? `录制中 · ${recordStatus.frames} 帧`
                  : recordStatus?.dataset_name
                    ? `已停止 · ${recordStatus.frames} 帧`
                    : "未开始"}
              </p>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={startRecording}
                  disabled={!selected || !leaseHeld || recordStatus?.recording || busy !== null}
                >
                  开始录制
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={stopRecording}
                  disabled={!recordStatus?.recording || busy !== null}
                >
                  停止
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>

      <details className="rounded-lg border border-white/10 bg-surface/50">
        <summary className="flex cursor-pointer items-center justify-between px-4 py-3 text-xs text-gray-200">
          <span className="flex items-center gap-2">
            <Radio className="h-3.5 w-3.5 text-accent" />
            连接诊断与命令预检
          </span>
          <span className="flex items-center gap-2 text-[11px] text-muted">
            <Badge variant={gatewayConfig?.mode === "embedded" ? "warning" : "success"}>
              {gatewayConfig?.mode ?? "--"}
            </Badge>
            <Badge variant={devices.length > 0 ? "success" : "muted"}>
              {devices.length} 台设备
            </Badge>
            展开详情
          </span>
        </summary>
        <div className="grid grid-cols-1 gap-3 border-t border-white/10 p-4 text-xs md:grid-cols-3">
          <div className="rounded-md bg-white/[0.03] p-3">
            <p className="meta-label mb-2">Gateway 上游</p>
            <p className="truncate text-[11px] text-gray-300">station: {gatewayConfig?.station_url ?? "--"}</p>
            <p className="truncate text-[11px] text-gray-300">ws: {gatewayConfig?.ws_url ?? "--"}</p>
            <p className="truncate text-[11px] text-gray-300">gui: {gatewayConfig?.gui_url ?? "--"}</p>
          </div>
          <div className="rounded-md bg-white/[0.03] p-3">
            <p className="meta-label mb-2">已发现设备</p>
            <div className="flex flex-wrap gap-1">
              {devices.length === 0 && <span className="text-muted">未发现设备</span>}
              {devices.map((device) => (
                <Badge key={device.id} variant={device.connected ? "success" : "muted"}>
                  {device.id}
                </Badge>
              ))}
            </div>
          </div>
          <div className="rounded-md bg-white/[0.03] p-3">
            <p className="meta-label mb-2">服务端口</p>
            <div className="grid grid-cols-2 gap-1">
              {services
                ? Object.entries(services).map(([name, ok]) => (
                    <div key={name} className="flex items-center justify-between text-[11px]">
                      <span className="text-muted">{name}</span>
                      <Badge variant={ok ? "success" : "danger"}>{ok ? "UP" : "DOWN"}</Badge>
                    </div>
                  ))
                : (
                  <span className="text-muted">服务状态不可用</span>
                )}
            </div>
          </div>
          <div className="col-span-full rounded-md border border-white/10 bg-black/20 p-3">
            <p className="meta-label mb-2">ControlGate 命令预检</p>
            <div className="flex flex-wrap gap-2">
              {controlCommands.map((command) => (
                <Button key={command.type} size="sm" variant="outline" disabled={!leaseHeld || busy === `precheck-${command.type}`} onClick={() => precheck(command.type)}>
                  {command.label}
                </Button>
              ))}
            </div>
            {gateResult && (
              <div className="mt-2 flex items-center gap-2 text-xs">
                <Badge variant={gateResult.allowed ? "success" : "danger"}>{gateResult.allowed ? "允许" : "拒绝"}</Badge>
                <span className={gateResult.allowed ? "text-green-300" : "text-red-300"}>{gateResult.reason}</span>
              </div>
            )}
          </div>
          <div className="col-span-full flex items-center gap-2 text-muted">
            <Radio className="h-3.5 w-3.5" />
            心跳 {selectedStatus.heartbeat_age_ms ?? "--"} ms · {selectedStatus.note}
          </div>
        </div>
      </details>

      <RobotConfigDialog
        open={configOpen}
        onOpenChange={setConfigOpen}
        robot={selected}
        profiles={profiles}
        devices={devices}
        capabilities={rmeCapabilities}
        cameras={selectedCameras}
        joints={selectedJoints}
        onCamerasChange={setSelectedCameras}
        onJointsChange={setSelectedJoints}
        onSave={handleSaveRobot}
        onRemove={() => {
          removeSelected();
          setConfigOpen(false);
        }}
      />

      <AddRobotDialog
        open={addOpen}
        onOpenChange={setAddOpen}
        profiles={profiles}
        devices={devices}
        defaultStationUrl={gatewayConfig?.station_url}
        onAdd={handleAddRobot}
      />

      <Dialog open={estopConfirm} onOpenChange={setEstopConfirm}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{estopped ? "确认解除急停？" : "确认触发急停？"}</DialogTitle>
            <DialogDescription>
              {estopped
                ? "解除后需要重新获取控制租约才能下发控制命令。"
                : "急停会立即清空租约并阻断所有控制命令，确认机器人处于安全状态。"}
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setEstopConfirm(false)}>
              取消
            </Button>
            <Button variant="danger" onClick={toggleEstop}>
              {estopped ? "解除急停" : "确认急停"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
