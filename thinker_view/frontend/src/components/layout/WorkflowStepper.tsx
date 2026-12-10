import { Database, GitBranch, Rocket, Workflow } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { PageKey } from "@/components/layout/Sidebar";

interface WorkflowStepperProps {
  active: PageKey;
  onNavigate: (page: PageKey) => void;
  robotConnected: boolean;
}

const stages: { key: PageKey; label: string; hint: string; icon: typeof Workflow }[] = [
  { key: "robot", label: "机器人", hint: "添加 / 配置 / 连接 / 控制", icon: Workflow },
  { key: "datasets", label: "数据采集", hint: "录制与数据集浏览", icon: Database },
  { key: "training", label: "策略训练", hint: "任务、曲线与 checkpoint", icon: GitBranch },
  { key: "deployment", label: "部署推理", hint: "rollout 与常驻服务", icon: Rocket },
];

export function WorkflowStepper({ active, onNavigate, robotConnected }: WorkflowStepperProps) {
  const current =
    active === "workspace" || active === "simulation" || active === "home" ? "robot" : active;

  return (
    <div className="mb-4 grid grid-cols-1 gap-2 md:grid-cols-4">
      {stages.map(({ key, label, hint, icon: Icon }, index) => {
        const isActive = current === key;
        const badge =
          key === "robot"
            ? robotConnected
              ? "已连接"
              : "待连接"
            : isActive
              ? "当前阶段"
              : "待细化";
        return (
          <button
            key={key}
            type="button"
            onClick={() => onNavigate(key)}
            className={cn(
              "flex items-center gap-3 rounded-lg border px-3 py-2.5 text-left transition-all",
              isActive
                ? "border-accent/40 bg-accent/10 shadow-glow"
                : "border-white/10 bg-white/[0.02] hover:border-white/20 hover:bg-white/[0.05]",
            )}
          >
            <span
              className={cn(
                "flex h-8 w-8 shrink-0 items-center justify-center rounded-md border text-xs font-semibold",
                isActive ? "border-accent/50 bg-accent/20 text-white" : "border-white/10 bg-black/20 text-muted",
              )}
            >
              {index + 1}
            </span>
            <span className="flex min-w-0 flex-1 flex-col">
              <span className="flex items-center gap-2 text-[13px] font-medium text-white">
                <Icon className="h-3.5 w-3.5 text-accent" />
                {label}
              </span>
              <span className="truncate text-[10px] text-muted">{hint}</span>
            </span>
            <Badge variant={isActive ? "accent" : "muted"}>{badge}</Badge>
          </button>
        );
      })}
    </div>
  );
}
