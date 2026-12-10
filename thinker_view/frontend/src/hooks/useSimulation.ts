import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/apiClient";
import type { SimulationActionResult, SimulationOption, SimulationStatus } from "@/lib/types";

const SCENE_KEY = "thinker-labview.simulation-scene";

function stamp(): string {
  return new Date().toLocaleTimeString();
}

export function useSimulation() {
  const [status, setStatus] = useState<SimulationStatus | null>(null);
  const [options, setOptions] = useState<SimulationOption[]>([]);
  const [scene, setSceneState] = useState(() => localStorage.getItem(SCENE_KEY) ?? "");
  const [logs, setLogs] = useState("");
  const [lastAction, setLastAction] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const setScene = useCallback((value: string) => {
    setSceneState(value);
    localStorage.setItem(SCENE_KEY, value);
  }, []);

  const refresh = useCallback(async () => {
    try {
      const [nextStatus, nextOptions] = await Promise.all([
        api.get<SimulationStatus>("/simulation/status"),
        api.get<SimulationOption[]>("/simulation/options"),
      ]);
      setStatus(nextStatus);
      setOptions(nextOptions);
      if (!scene && nextStatus.task && nextOptions.some((item) => item.task === nextStatus.task)) {
        setScene(nextStatus.task);
      } else if (!scene && nextOptions.length > 0) {
        setScene(nextOptions[0].task);
      }
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    }
  }, [scene, setScene]);

  const loadLogs = useCallback(async (tail = 200) => {
    try {
      const data = await api.get<{ ok: boolean; logs: string }>(`/simulation/logs?tail=${tail}`);
      setLogs(data.logs || "");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    }
  }, []);

  const act = useCallback(
    async (action: "start" | "stop", selectedScene?: string) => {
      setBusy(action);
      setError(null);
      try {
        const suffix = action === "start" && selectedScene
          ? `?scene=${encodeURIComponent(selectedScene)}`
          : "";
        const result = await api.post<SimulationActionResult>(`/simulation/${action}${suffix}`, {});
        const label = action === "start" ? `启动场景 ${selectedScene ?? ""}` : "停止场景";
        setLastAction(
          `[${stamp()}] ${label} · ${result.ok ? "成功" : "失败"}${result.output ? ` · ${result.output.trim()}` : ""}`,
        );
        if (!result.ok) {
          setError(result.output || `${action} failed`);
        }
        if (action === "start" && selectedScene) {
          setScene(selectedScene);
        }
        await Promise.all([refresh(), loadLogs()]);
      } catch (caught) {
        setLastAction(`[${stamp()}] 场景操作失败 · ${caught instanceof Error ? caught.message : String(caught)}`);
        setError(caught instanceof Error ? caught.message : String(caught));
      } finally {
        setBusy(null);
      }
    },
    [loadLogs, refresh, setScene],
  );

  const containerAct = useCallback(
    async (action: "start" | "stop" | "restart") => {
      setBusy(`container-${action}`);
      setError(null);
      try {
        const result = await api.post<SimulationActionResult>(`/simulation/container/${action}`, {});
        setLastAction(
          `[${stamp()}] 容器 ${action} · ${result.ok ? "成功" : "失败"}${result.output ? ` · ${result.output.trim()}` : ""}`,
        );
        if (!result.ok) {
          setError(result.output || `container ${action} failed`);
        }
        await Promise.all([refresh(), loadLogs()]);
      } catch (caught) {
        setLastAction(`[${stamp()}] 容器操作失败 · ${caught instanceof Error ? caught.message : String(caught)}`);
        setError(caught instanceof Error ? caught.message : String(caught));
      } finally {
        setBusy(null);
      }
    },
    [loadLogs, refresh],
  );

  useEffect(() => {
    void refresh();
    // run once; refresh itself tracks scene for subsequent calls
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return {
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
  };
}
