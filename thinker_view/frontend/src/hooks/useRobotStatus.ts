import { useCallback, useEffect, useMemo, useState } from "react";
import { api, subscribe } from "@/lib/apiClient";
import type { LeaseInfo, RobotStatus } from "@/lib/types";

const OCCUPIED = new Set(["rme_control", "deploying", "inferencing", "replaying"]);

const disconnected: RobotStatus = {
  robot_id: "tienkung_dex",
  connected: false,
  estopped: false,
  lease: "idle",
  lease_owner: null,
  joint_positions: [],
  joint_names: [],
  heartbeat_age_ms: null,
  note: "RME station 未连接，真机控制不可用",
};

export function useRobotStatus(robotId = "tienkung_dex") {
  const [status, setStatus] = useState<RobotStatus>({ ...disconnected, robot_id: robotId });

  const refresh = useCallback(async () => {
    try {
      setStatus(await api.get<RobotStatus>(`/rme/status?robot_id=${encodeURIComponent(robotId)}`));
    } catch (error) {
      console.error("机器人状态接口不可用", error);
      setStatus({ ...disconnected, robot_id: robotId });
    }
  }, [robotId]);

  useEffect(() => {
    void refresh();
    const stop = subscribe<RobotStatus>(`robot.${robotId}`, (payload) => setStatus(payload));
    const timer = setInterval(() => void refresh(), 5000);
    return () => { clearInterval(timer); stop(); };
  }, [refresh, robotId]);

  const lease = useMemo<LeaseInfo>(() => {
    const occupied = OCCUPIED.has(status.lease);
    return {
      state: status.lease,
      owner: status.lease_owner,
      reason: status.estopped
        ? "急停生效，控制命令已阻断"
        : occupied ? "机器人已被其他任务占用" : "当前无任务占用机器人",
      can_control: !occupied && !status.estopped,
      gate_allowed: occupied && !status.estopped,
    };
  }, [status]);

  return { status, lease, refresh };
}
