import { useEffect, useMemo, useState } from "react";
import { Trash2 } from "lucide-react";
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
import { profileTarget } from "@/lib/robotRegistry";
import type { RmeCapabilities, RmeDevice, RmeJointInfo, RobotDeviceConfig, RobotProfile } from "@/lib/types";

const selectClass =
  "flex h-9 w-full rounded-md border border-white/10 bg-black/25 px-2 text-sm text-white outline-none focus:border-accent/60";

interface RobotConfigDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  robot: RobotDeviceConfig | null;
  profiles: RobotProfile[];
  devices: RmeDevice[];
  capabilities?: RmeCapabilities | null;
  cameras: string[];
  joints: string[];
  onCamerasChange: (cameras: string[]) => void;
  onJointsChange: (joints: string[]) => void;
  onSave: (robot: RobotDeviceConfig) => void;
  onRemove: (robot: RobotDeviceConfig) => void;
}

export function RobotConfigDialog({
  open,
  onOpenChange,
  robot,
  profiles,
  devices,
  capabilities,
  cameras,
  joints,
  onCamerasChange,
  onJointsChange,
  onSave,
  onRemove,
}: RobotConfigDialogProps) {
  const [draft, setDraft] = useState<RobotDeviceConfig | null>(null);
  const [jointFilter, setJointFilter] = useState("");

  useEffect(() => {
    if (open && robot) {
      setDraft({
        ...robot,
        capture: robot.capture ?? { fps: 30, stateSource: "rme_status", actionSource: "action_echo" },
      });
      const profile = profiles.find((item) => item.robot_id === robot.profileId);
      const profileCameras = Object.keys(profile?.camera_bindings ?? {});
      const sdkToModel = new Map(
        (capabilities?.modelJoints || []).map((joint) => [joint.sdkName || joint.name, joint.name]),
      );
      const defaultJoints = (
        robot.observationJoints?.length
          ? robot.observationJoints
          : robot.actionJoints?.length
            ? robot.actionJoints
            : (profile?.joint_names ?? [])
      ).map((name) => sdkToModel.get(name) || name);
      onJointsChange(defaultJoints);
      if (cameras.length === 0 && profileCameras.length > 0) onCamerasChange(profileCameras);
    }
    // initialize when dialog opens
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, robot]);

  const selectedProfile = profiles.find(
    (profile) => profile.robot_id === (draft?.profileId ?? robot?.profileId),
  );
  const handOptions = useMemo(() => {
    const values = profiles.map((profile) => profile.hand_type);
    if (selectedProfile?.hand_type) values.unshift(selectedProfile.hand_type);
    if (draft?.handType) values.unshift(draft.handType);
    return Array.from(new Set(values.filter(Boolean)));
  }, [draft?.handType, profiles, selectedProfile?.hand_type]);

  const cameraOptions = Object.keys(selectedProfile?.camera_bindings ?? {});
  const sdkToModel = new Map(
    (capabilities?.modelJoints || []).map((joint) => [joint.sdkName || joint.name, joint.name]),
  );
  const modelJoints = capabilities?.modelJoints || [];
  const jointOptions: RmeJointInfo[] = modelJoints.length
    ? modelJoints
    : Array.from(new Set([
      ...(capabilities?.deviceJoints || []).map((joint) => ({
        name: joint.name,
        sdkName: joint.sdkName || joint.name,
        group: joint.group,
      })),
      ...(selectedProfile?.joint_names ?? []).map((name) => ({ name, sdkName: name })),
    ]));
  const groupedJoints = useMemo(() => {
    const order = [
      "head",
      "leftArm", "rightArm", "arm",
      "leftHand", "rightHand", "hand",
      "waist",
      "leftLeg", "rightLeg", "leg",
      "other",
    ];
    const labels: Record<string, string> = {
      head: "头部",
      leftArm: "左臂",
      rightArm: "右臂",
      arm: "手臂",
      leftHand: "左手",
      rightHand: "右手",
      hand: "手部",
      waist: "腰部",
      leftLeg: "左腿",
      rightLeg: "右腿",
      leg: "腿部",
      other: "其他",
    };
    const query = jointFilter.trim().toLowerCase();
    const groups = new Map<string, string[]>();
    for (const joint of jointOptions) {
      if (query && !joint.name.toLowerCase().includes(query)
        && !(joint.sdkName || "").toLowerCase().includes(query)) continue;
      const part = joint.part || joint.group || "other";
      const group = order.includes(part) ? part : "other";
      if (!groups.has(group)) groups.set(group, []);
      groups.get(group)!.push(joint.name);
    }
    return order
      .filter((group) => groups.has(group))
      .map((group) => ({ group, label: labels[group], joints: groups.get(group)! }));
  }, [jointFilter, jointOptions]);
  const visibleJointNames = groupedJoints.flatMap((group) => group.joints);

  function handleProfileChange(profileId: string) {
    const profile = profiles.find((item) => item.robot_id === profileId);
    if (!profile || !draft) return;
    setDraft({
      ...draft,
      profileId,
      target: profileTarget(profile),
      robotId: profile.robot_id,
      deviceId: profile.rme_device_id || profile.robot_id,
      leaseRobotId: profile.rme_model || profile.robot_id.replace(/_sim$/, ""),
      handType: profile.hand_type,
      actionDim: profile.action_dim,
      transport: profile.transport,
      executionTarget: profile.execution_target,
      maturity: profile.maturity,
    });
    onCamerasChange(Object.keys(profile.camera_bindings ?? {}));
    onJointsChange((profile.joint_names ?? []).map((name) => sdkToModel.get(name) || name));
  }

  function toggleCamera(camera: string) {
    onCamerasChange(
      cameras.includes(camera) ? cameras.filter((item) => item !== camera) : [...cameras, camera],
    );
  }

  function toggleJoint(joint: string) {
    onJointsChange(joints.includes(joint) ? joints.filter((item) => item !== joint) : [...joints, joint]);
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[88vh] max-w-3xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>机器人配置</DialogTitle>
          <DialogDescription>
            配置连接参数、手型、相机和采集关节。保存后遥操作与采集界面会自动使用该配置。
          </DialogDescription>
        </DialogHeader>

        {!draft ? (
          <p className="text-xs text-muted">请先选择机器人。</p>
        ) : (
          <div className="flex flex-col gap-4">
            <div className="flex items-center justify-between rounded-md bg-white/[0.03] px-3 py-2">
              <div>
                <p className="meta-label">Profile 来源</p>
                <p className="mt-1 text-xs text-gray-200">
                  {draft.target === "sim" ? "仿真 Profile" : "真机 Profile"}
                </p>
              </div>
              <Badge variant={draft.target === "sim" ? "accent" : "warning"}>
                {draft.target === "sim" ? "SIM" : "REAL"}
              </Badge>
            </div>

            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <label className="flex flex-col gap-1">
                <span className="meta-label">显示名称</span>
                <Input value={draft.name} onChange={(event) => setDraft({ ...draft, name: event.target.value })} />
              </label>
              <label className="flex flex-col gap-1">
                <span className="meta-label">机型 Profile</span>
                <select className={selectClass} value={draft.profileId} onChange={(event) => handleProfileChange(event.target.value)}>
                  {profiles.map((profile) => (
                    <option key={profile.robot_id} value={profile.robot_id}>
                      {profile.display_name} ({profile.robot_id})
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="meta-label">RME Device ID</span>
                <Input list="config-device-options" value={draft.deviceId} onChange={(event) => setDraft({ ...draft, deviceId: event.target.value })} />
                <datalist id="config-device-options">
                  {devices.map((device) => <option key={device.id} value={device.id}>{device.model ?? device.state ?? ""}</option>)}
                </datalist>
              </label>
              <label className="flex flex-col gap-1">
                <span className="meta-label">Station URL</span>
                <Input value={draft.stationUrl ?? ""} onChange={(event) => setDraft({ ...draft, stationUrl: event.target.value })} placeholder="留空则使用全局 Gateway" />
              </label>
              <label className="flex flex-col gap-1">
                <span className="meta-label">手型</span>
                <select className={selectClass} value={draft.handType} onChange={(event) => setDraft({ ...draft, handType: event.target.value })}>
                  {handOptions.map((hand) => <option key={hand} value={hand}>{hand}</option>)}
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="meta-label">Action 维度（自动计算）</span>
                <Input readOnly value={joints.length} />
              </label>
            </div>

            <div className="rounded-lg border border-white/10 bg-black/20 p-3">
              <p className="meta-label mb-2">采集相机</p>
              <div className="flex flex-wrap gap-2">
                {cameraOptions.length === 0 && <p className="text-xs text-muted">Profile 未声明相机。</p>}
                {cameraOptions.map((camera) => (
                  <label key={camera} className="flex items-center gap-2 rounded-md border border-white/10 px-2 py-1 text-xs">
                    <input type="checkbox" checked={cameras.includes(camera)} onChange={() => toggleCamera(camera)} />
                    {camera}
                  </label>
                ))}
              </div>
            </div>

            <div className="rounded-lg border border-white/10 bg-black/20 p-3">
              <div className="mb-2 flex items-center justify-between">
                <div>
                  <p className="meta-label">关节（Action / Observation 共用）</p>
                  <p className="mt-1 text-[10px] text-muted">
                    已选 {joints.length} / 可选 {jointOptions.length}
                  </p>
                </div>
                <div className="flex gap-1">
                  <Button size="sm" variant="ghost" onClick={() => onJointsChange(visibleJointNames)}>全选当前</Button>
                  <Button size="sm" variant="ghost" onClick={() => onJointsChange([])}>清空</Button>
                </div>
              </div>
              <Input
                className="mb-2 h-8"
                placeholder="搜索关节名 / SDK 名"
                value={jointFilter}
                onChange={(event) => setJointFilter(event.target.value)}
              />
              <div className="max-h-[320px] overflow-auto">
                {groupedJoints.map((group) => (
                  <div key={group.group} className="mb-2">
                    <p className="mb-1 text-[10px] font-medium text-cyan-300">
                      {group.label} · {group.joints.length}
                    </p>
                    <div className="grid grid-cols-2 gap-1 md:grid-cols-3">
                      {group.joints.map((joint) => (
                        <label key={joint} className="flex items-center gap-2 truncate rounded bg-white/[0.03] px-2 py-1 text-[11px]">
                          <input type="checkbox" checked={joints.includes(joint)} onChange={() => toggleJoint(joint)} />
                          {joint}
                        </label>
                      ))}
                    </div>
                  </div>
                ))}
                {jointOptions.length === 0 && (
                  <p className="text-xs text-muted">连接 RME 后加载 RME 机型关节分类。</p>
                )}
              </div>
              <p className="mt-2 text-[10px] text-muted">
                列表来自 RME 可控/可观测关节与 URDF 主动关节；选中数量同时作为 actionDim 和 observation 维度。
              </p>
            </div>

            <div className="grid grid-cols-1 gap-2 rounded-lg border border-white/10 bg-black/20 p-3 md:grid-cols-3">
              <label className="flex flex-col gap-1">
                <span className="meta-label">采集 FPS</span>
                <Input
                  type="number"
                  min={1}
                  max={120}
                  value={draft.capture?.fps ?? 30}
                  onChange={(event) => setDraft({
                    ...draft,
                    capture: {
                      fps: Number(event.target.value) || 30,
                      stateSource: draft.capture?.stateSource ?? "rme_status",
                      actionSource: draft.capture?.actionSource ?? "action_echo",
                    },
                  })}
                />
              </label>
              <label className="flex flex-col gap-1">
                <span className="meta-label">状态来源</span>
                <select
                  className={selectClass}
                  value={draft.capture?.stateSource ?? "rme_status"}
                  onChange={(event) => setDraft({
                    ...draft,
                    capture: {
                      fps: draft.capture?.fps ?? 30,
                      stateSource: event.target.value as NonNullable<RobotDeviceConfig["capture"]>["stateSource"],
                      actionSource: draft.capture?.actionSource ?? "action_echo",
                    },
                  })}
                >
                  <option value="rme_status">rme_status</option>
                  <option value="action_echo">action_echo</option>
                  <option value="state_delta">state_delta</option>
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="meta-label">动作来源</span>
                <select
                  className={selectClass}
                  value={draft.capture?.actionSource ?? "action_echo"}
                  onChange={(event) => setDraft({
                    ...draft,
                    capture: {
                      fps: draft.capture?.fps ?? 30,
                      stateSource: draft.capture?.stateSource ?? "rme_status",
                      actionSource: event.target.value as NonNullable<RobotDeviceConfig["capture"]>["actionSource"],
                    },
                  })}
                >
                  <option value="action_echo">action_echo</option>
                  <option value="gui_capture">gui_capture</option>
                  <option value="state_delta">state_delta</option>
                </select>
              </label>
            </div>

            <div className="rounded-lg bg-white/[0.03] px-3 py-2 text-xs text-muted">
              <p>相机：{cameras.join(", ") || "--"}</p>
              <p className="mt-1">
                Action / Observation：{joints.length} 维 · FPS：{draft.capture?.fps ?? 30} · 手型：{draft.handType}
              </p>
            </div>
          </div>
        )}

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>取消</Button>
          {draft && (
            <>
              <Button variant="outline" onClick={() => onRemove(draft)}>
                <Trash2 className="h-3.5 w-3.5" />
                移除
              </Button>
              <Button onClick={() => {
                onCamerasChange(cameras);
                onJointsChange(joints);
                onSave({
                  ...draft,
                  actionDim: joints.length,
                  actionJoints: joints,
                  observationJoints: joints,
                  cameras,
                  capture: draft.capture ?? { fps: 30, stateSource: "rme_status", actionSource: "action_echo" },
                });
                onOpenChange(false);
              }}>
                保存配置
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
