import { useCallback, useEffect, useRef, useState } from "react";
import { Maximize2, Minimize2, PlugZap, ShieldAlert, Unplug } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { RmeCapabilities, RobotStatus } from "@/lib/types";

interface RmeCommandResponse {
  ok: boolean;
  command: string;
  result?: {
    state?: string;
    stateMessage?: string;
    deviceId?: string | null;
    connected?: boolean;
    syncControlEnabled?: boolean;
  };
  error?: string;
}

interface RmeWorkbenchPanelProps {
  status: RobotStatus;
  canControl: boolean;
  deviceId: string;
  stationUrl?: string;
  model?: string;
  endEffector?: string;
  autoSync?: boolean;
  onCapabilities?: (capabilities: RmeCapabilities) => void;
  onConnectionChange?: (connected: boolean) => void;
}

export function RmeWorkbenchPanel({
  status,
  canControl,
  deviceId,
  stationUrl,
  model,
  endEffector,
  autoSync = false,
  onCapabilities,
  onConnectionChange,
}: RmeWorkbenchPanelProps) {
  const [loaded, setLoaded] = useState(false);
  const [iframeSrc] = useState(() => `/rme/?v=${Date.now()}`);
  const [bridgeReady, setBridgeReady] = useState(false);
  const [configSynced, setConfigSynced] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [rmeState, setRmeState] = useState("idle");
  const [syncEnabled, setSyncEnabled] = useState(false);
  const [rmeMessage, setRmeMessage] = useState("");
  const iframeRef = useRef<HTMLIFrameElement>(null);
  const pendingRef = useRef(
    new Map<string, { resolve: (value: RmeCommandResponse) => void; reject: (error: Error) => void }>(),
  );
  const seqRef = useRef(0);

  useEffect(() => {
    const handler = (event: MessageEvent) => {
      if (event.source !== iframeRef.current?.contentWindow) return;
      if (event.origin !== window.location.origin) return;
      const data = event.data;
      if (!data || data.source !== "robotmotion-editor") return;

      if (data.type === "rme-response") {
        const pending = pendingRef.current.get(String(data.id));
        if (pending) {
          pendingRef.current.delete(String(data.id));
          pending.resolve(data as RmeCommandResponse);
        }
      }
      if (data.type === "rme-event" && data.event === "bridge-ready") {
        setBridgeReady(true);
        setSyncEnabled(Boolean(data.payload?.syncControlEnabled));
      }
      if (data.type === "rme-event" && data.event === "connection-state") {
        const nextState = String(data.payload?.state ?? "idle");
        setRmeState(nextState);
        onConnectionChange?.(nextState === "connected");
        setRmeMessage(String(data.payload?.message ?? ""));
      }
    };
    window.addEventListener("message", handler);
    return () => window.removeEventListener("message", handler);
  }, []);

  const sendCommand = useCallback((command: string, payload: Record<string, unknown>) => {
    return new Promise<RmeCommandResponse>((resolve, reject) => {
      const iframeWindow = iframeRef.current?.contentWindow;
      if (!iframeWindow) {
        reject(new Error("RME iframe 尚未加载"));
        return;
      }
      seqRef.current += 1;
      const id = `labview-${Date.now()}-${seqRef.current}`;
      const timeout = window.setTimeout(() => {
        pendingRef.current.delete(id);
        reject(new Error(`RME 命令超时: ${command}`));
      }, 15000);
      pendingRef.current.set(id, {
        resolve: (value) => {
          window.clearTimeout(timeout);
          resolve(value);
        },
        reject: (error) => {
          window.clearTimeout(timeout);
          reject(error);
        },
      });
      iframeWindow.postMessage(
        {
          source: "thinker-labview",
          type: "rme-command",
          version: 1,
          timestamp: Date.now(),
          id,
          command,
          payload,
        },
        window.location.origin,
      );
    });
  }, []);

  const refreshCapabilities = useCallback(async () => {
    try {
      const response = await sendCommand("getCapabilities", {});
      if (response.ok && response.result && onCapabilities) {
        onCapabilities(response.result as unknown as RmeCapabilities);
      }
    } catch {
      // capability probing is optional
    }
  }, [onCapabilities, sendCommand]);

  const configureRme = useCallback(async () => {
    if (!bridgeReady) {
      return;
    }
    try {
      const address = stationUrl || `${window.location.protocol}//${window.location.hostname}:8090`;
      const response = await sendCommand("configure", {
        address,
        deviceId,
        model,
        endEffector,
      });
      setConfigSynced(response.ok);
      if (!response.ok) {
        setRmeMessage(response.error || "RME 配置同步失败");
      }
      await refreshCapabilities();
    } catch {
      setConfigSynced(false);
    }
  }, [bridgeReady, deviceId, endEffector, model, refreshCapabilities, sendCommand, stationUrl]);

  useEffect(() => {
    setConfigSynced(false);
    void configureRme();
  }, [configureRme]);

  async function connectRme() {
    setBusy(true);
    try {
      const address = stationUrl || `${window.location.protocol}//${window.location.hostname}:8090`;
      const response = await sendCommand("connect", {
        address,
        deviceId,
        model,
        endEffector,
        autoSync,
      });
      const nextState = response.result?.state ?? (response.ok ? "connected" : "error");
      setRmeState(nextState);
      onConnectionChange?.(nextState === "connected");
      setSyncEnabled(Boolean(response.result?.syncControlEnabled));
      setRmeMessage(response.error || response.result?.stateMessage || "");
      if (response.ok) {
        await refreshCapabilities();
      }
    } catch (error) {
      setRmeState("error");
      setRmeMessage(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  async function disconnectRme() {
    setBusy(true);
    try {
      const response = await sendCommand("disconnect", {});
      setRmeState(response.result?.state ?? "idle");
      onConnectionChange?.(false);
      setSyncEnabled(false);
      setRmeMessage(response.error || "");
    } catch (error) {
      setRmeMessage(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  async function toggleSync() {
    setBusy(true);
    try {
      const next = !syncEnabled;
      const response = await sendCommand("setSyncControl", { enabled: next });
      setSyncEnabled(Boolean(response.result?.syncControlEnabled));
      setRmeMessage(
        response.ok
          ? next
            ? "视口同步控制已开启：现在可以拖动 URDF 关节控制机器人。"
            : "视口同步控制已关闭。"
          : `同步控制失败：${response.error || "未知原因"}`,
      );
    } catch (error) {
      setRmeMessage(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  async function verifyControl() {
    setBusy(true);
    try {
      const targets: Record<string, number> = {};
      status.joint_names.forEach((name, index) => {
        if (typeof status.joint_positions[index] === "number") {
          targets[name] = status.joint_positions[index];
        }
      });
      const response = await sendCommand("sendControl", {
        message: { type: "joint_targets", targets },
      });
      setRmeMessage(
        response.ok
          ? "控制链路已验证：joint_targets ACK accepted=True"
          : `控制验证失败：${response.error || "未知原因"}`,
      );
    } catch (error) {
      setRmeMessage(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={cn("glass-card relative overflow-hidden", fullscreen ? "fixed inset-4 z-50" : "h-[560px]")}>
      <div className="flex h-11 items-center justify-between border-b border-white/10 px-4">
        <div className="flex items-center gap-2">
          <span className="panel-title">RME 遥操作工作台</span>
          <Badge variant={loaded ? "success" : "muted"}>{loaded ? "GUI 已加载" : "GUI 加载中"}</Badge>
          <Badge variant={bridgeReady && configSynced ? "success" : "muted"}>
            {bridgeReady && configSynced ? "配置已同步" : "配置同步中"}
          </Badge>
          <Badge variant={rmeState === "connected" ? "success" : rmeState === "error" ? "danger" : "muted"}>
            RME {rmeState}
          </Badge>
          <Badge variant={syncEnabled ? "success" : "muted"}>
            {syncEnabled ? "视口同步开启" : "视口同步关闭"}
          </Badge>
        </div>
        <div className="flex items-center gap-1">
          <Button size="sm" onClick={() => void connectRme()} disabled={!bridgeReady || busy}>
            <PlugZap className="h-3.5 w-3.5" />
            连接 RME
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => void disconnectRme()}
            disabled={!bridgeReady || busy || rmeState !== "connected"}
          >
            <Unplug className="h-3.5 w-3.5" />
            断开
          </Button>
          <Button
            size="sm"
            variant={syncEnabled ? "outline" : "default"}
            onClick={() => void toggleSync()}
            disabled={!bridgeReady || busy || rmeState !== "connected"}
            title="开启后拖动 URDF 关节会实时下发到机器人"
          >
            {syncEnabled ? "关闭同步" : "开启同步"}
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => void verifyControl()}
            disabled={!bridgeReady || busy || rmeState !== "connected"}
            title="以当前关节位置下发一次 joint_targets，验证 RME 控制链路"
          >
            校验控制
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setFullscreen((value) => !value)}
            title={fullscreen ? "退出全屏" : "全屏显示"}
          >
            {fullscreen ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
          </Button>
        </div>
      </div>
      <iframe
        ref={iframeRef}
        src={iframeSrc}
        title="RobotMotion-Editor 遥操作界面"
        className="h-[calc(100%-2.75rem)] w-full border-0 bg-[#0B1220]"
        onLoad={() => setLoaded(true)}
      />
      {rmeMessage && (
        <div className="absolute left-4 top-14 max-w-[70%] rounded-md border border-white/10 bg-surface/95 px-3 py-2 text-[11px] text-amber-300 shadow-glass">
          {rmeMessage}
        </div>
      )}
      {!canControl && (
        <div className="absolute inset-x-0 bottom-0 flex items-center gap-2 border-t border-danger/30 bg-danger/15 px-4 py-2 text-xs text-red-300 backdrop-blur-sm">
          <ShieldAlert className="h-4 w-4" />
          ControlGate 已阻断控制消息：当前机器人未持有可操作租约，急停命令仍可下发。
        </div>
      )}
      {!status.connected && (
        <div className="absolute left-4 top-14 rounded-md border border-amber-400/30 bg-surface/90 px-3 py-2 text-xs text-amber-300 shadow-glass">
          RME station 未连接，RME GUI 操作不会下发到真机。
        </div>
      )}
    </div>
  );
}
