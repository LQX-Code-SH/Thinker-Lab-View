import { useEffect, useState } from "react";
import { Bot, Cable, CheckCircle2, Loader2, Radio, Server, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/apiClient";
import { nextRobotId, profileTarget, profileToRobot } from "@/lib/robotRegistry";
import type { RmeDevice, RobotDeviceConfig, RobotProfile, RobotStatus } from "@/lib/types";

const inputClass =
  "flex h-9 w-full rounded-md border border-white/10 bg-black/25 px-3 text-sm text-white outline-none focus:border-accent/60";

interface AddRobotDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  profiles: RobotProfile[];
  devices: RmeDevice[];
  defaultStationUrl?: string;
  onAdd: (robot: RobotDeviceConfig) => void;
}

export function AddRobotDialog({
  open,
  onOpenChange,
  profiles,
  devices,
  defaultStationUrl,
  onAdd,
}: AddRobotDialogProps) {
  const [profileId, setProfileId] = useState("");
  const [name, setName] = useState("");
  const [deviceId, setDeviceId] = useState("");
  const [stationUrl, setStationUrl] = useState("");
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<RobotStatus | null>(null);
  const [testError, setTestError] = useState("");

  const selectedProfile = profiles.find((profile) => profile.robot_id === profileId) ?? null;
  const target = selectedProfile ? profileTarget(selectedProfile) : "real";

  useEffect(() => {
    if (!open || profiles.length === 0) {
      return;
    }
    const profile = profiles.find((item) => item.robot_id === profileId) ?? profiles[0];
    setProfileId(profile.robot_id);
    setName(profile.display_name);
    setDeviceId(profile.rme_device_id || profile.robot_id);
    setStationUrl(defaultStationUrl ?? "");
    setTestResult(null);
    setTestError("");
    // initialize only when dialog opens
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, profiles, defaultStationUrl]);

  function handleProfileSelect(profile: RobotProfile) {
    setProfileId(profile.robot_id);
    setName(profile.display_name);
    setDeviceId(profile.rme_device_id || profile.robot_id);
    setTestResult(null);
    setTestError("");
  }

  async function testConnection() {
    if (!deviceId.trim()) {
      return;
    }
    setTesting(true);
    setTestResult(null);
    setTestError("");
    try {
      const params = new URLSearchParams({ robot_id: deviceId.trim() });
      if (stationUrl.trim()) {
        params.set("station_url", stationUrl.trim());
      }
      const status = await api.get<RobotStatus>(`/rme/status?${params.toString()}`);
      setTestResult(status);
    } catch (error) {
      setTestError(error instanceof Error ? error.message : String(error));
    } finally {
      setTesting(false);
    }
  }

  function submit() {
    if (!selectedProfile || !name.trim() || !deviceId.trim()) {
      return;
    }
    const robot = profileToRobot(
      selectedProfile,
      name.trim(),
      deviceId.trim(),
      stationUrl.trim() || undefined,
    );
    robot.id = nextRobotId();
    onAdd(robot);
    onOpenChange(false);
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] max-w-3xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>添加机器人</DialogTitle>
          <DialogDescription>
            选择机型 Profile 即确定真机或仿真；填写显示名称与 RME Device ID，可在添加前检测连接。
          </DialogDescription>
        </DialogHeader>

        <div className="flex flex-col gap-4">
          <section className="flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <p className="meta-label">1 · 选择机型 Profile</p>
              <Badge variant={target === "sim" ? "accent" : "warning"}>
                {target === "sim" ? "仿真 Profile" : "真机 Profile"}
              </Badge>
            </div>
            <div className="grid max-h-[240px] grid-cols-1 gap-2 overflow-y-auto pr-1 md:grid-cols-2">
              {profiles.map((profile) => {
                const isSelected = profile.robot_id === profileId;
                const profileTargetValue = profileTarget(profile);
                return (
                  <button
                    key={profile.robot_id}
                    type="button"
                    onClick={() => handleProfileSelect(profile)}
                    className={
                      isSelected
                        ? "rounded-lg border border-accent/50 bg-accent/10 p-3 text-left"
                        : "rounded-lg border border-white/10 bg-white/[0.02] p-3 text-left hover:bg-white/[0.05]"
                    }
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="flex items-center gap-2 text-[13px] font-medium text-white">
                        <Bot className="h-4 w-4 text-accent" />
                        {profile.display_name}
                      </span>
                      <Badge variant={profileTargetValue === "sim" ? "accent" : "warning"}>
                        {profileTargetValue === "sim" ? "SIM" : "REAL"}
                      </Badge>
                    </div>
                    <p className="mt-1 truncate font-mono text-[10px] text-muted">{profile.robot_id}</p>
                    <div className="mt-2 flex flex-wrap gap-1">
                      <Badge variant="outline">{profile.action_dim}D</Badge>
                      <Badge variant="outline">{profile.hand_type}</Badge>
                      <Badge variant="outline">{profile.maturity}</Badge>
                    </div>
                  </button>
                );
              })}
            </div>
          </section>

          <section className="flex flex-col gap-2">
            <p className="meta-label">2 · 机器人信息</p>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-muted">显示名称</span>
                <Input
                  value={name}
                  placeholder="例如：主臂 / 仿真 Dex"
                  onChange={(event) => setName(event.target.value)}
                />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-muted">RME Device ID</span>
                <Input
                  list="add-device-options"
                  value={deviceId}
                  placeholder={target === "sim" ? "sim-tienkung-dex" : "tienkung_dex"}
                  onChange={(event) => setDeviceId(event.target.value)}
                />
                <datalist id="add-device-options">
                  {devices.map((device) => (
                    <option key={device.id} value={device.id} />
                  ))}
                </datalist>
              </label>
            </div>
            <label className="flex flex-col gap-1">
              <span className="text-[11px] text-muted">Station URL（可选，覆盖全局 Gateway 上游）</span>
              <Input
                value={stationUrl}
                placeholder="例如：http://robot-host:8090"
                onChange={(event) => setStationUrl(event.target.value)}
              />
            </label>
            {devices.length > 0 && (
              <div className="flex flex-wrap items-center gap-1">
                <span className="mr-1 text-[10px] text-muted">发现的设备：</span>
                {devices.map((device) => (
                  <button
                    key={device.id}
                    type="button"
                    onClick={() => setDeviceId(device.id)}
                    className="rounded border border-white/10 bg-black/20 px-2 py-0.5 font-mono text-[10px] text-cyan-300 hover:border-accent/40"
                  >
                    {device.id}
                  </button>
                ))}
              </div>
            )}
          </section>

          <section className="flex flex-col gap-2 rounded-lg border border-white/10 bg-black/20 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="meta-label">3 · 添加前检测</p>
              <Button size="sm" variant="outline" onClick={() => void testConnection()} disabled={testing || !deviceId.trim()}>
                {testing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Radio className="h-3.5 w-3.5" />}
                检测连接
              </Button>
            </div>
            {testError && <p className="text-[11px] text-red-300">检测失败：{testError}</p>}
            {testResult && (
              <div className="flex flex-wrap items-center gap-2 text-[11px]">
                <Badge variant={testResult.connected ? "success" : "muted"}>
                  {testResult.connected ? "设备在线" : "设备离线"}
                </Badge>
                <Badge variant={testResult.estopped ? "danger" : "success"}>
                  {testResult.estopped ? "ESTOP" : "安全"}
                </Badge>
                <span className="text-muted">{testResult.note}</span>
              </div>
            )}
            {!testResult && !testError && (
              <p className="flex items-center gap-2 text-[11px] text-muted">
                <Server className="h-3.5 w-3.5" />
                可选：确认 device id 与 Gateway 上游是否可达。
              </p>
            )}
          </section>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            取消
          </Button>
          <Button onClick={submit} disabled={!selectedProfile || !name.trim() || !deviceId.trim()}>
            <CheckCircle2 className="h-3.5 w-3.5" />
            添加到机器人列表
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
