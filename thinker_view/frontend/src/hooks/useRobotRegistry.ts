import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/apiClient";
import { loadRobots, normalizeRobotConfigs, saveRobots } from "@/lib/robotRegistry";
import type { RobotDeviceConfig } from "@/lib/types";

export function useRobotRegistry() {
  const [robots, setRobots] = useState<RobotDeviceConfig[]>(loadRobots);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    let cancelled = false;
    void api.get<unknown>("/robot-configs")
      .then(async (payload) => {
        if (cancelled) return;
        const backendRobots = normalizeRobotConfigs(payload);
        if (backendRobots.length > 0) {
          setRobots(backendRobots);
        } else {
          const localRobots = loadRobots();
          if (localRobots.length > 0) {
            await api.put("/robot-configs", localRobots).catch(() => undefined);
          }
        }
      })
      .catch(() => undefined)
      .finally(() => {
        if (!cancelled) setLoaded(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    saveRobots(robots);
    if (!loaded) return;
    void api.put("/robot-configs", robots).catch(() => undefined);
  }, [loaded, robots]);

  const addRobot = useCallback((robot: RobotDeviceConfig) => {
    setRobots((current) => (current.some((item) => item.id === robot.id) ? current : [...current, robot]));
  }, []);

  const updateRobot = useCallback((id: string, patch: Partial<RobotDeviceConfig>) => {
    setRobots((current) => current.map((robot) => (robot.id === id ? { ...robot, ...patch } : robot)));
  }, []);

  const removeRobot = useCallback((id: string) => {
    setRobots((current) => current.filter((robot) => robot.id !== id));
  }, []);

  return { robots, addRobot, updateRobot, removeRobot };
}
