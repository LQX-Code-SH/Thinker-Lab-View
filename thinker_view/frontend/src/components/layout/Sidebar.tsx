import { Cpu, Database, GitBranch, LayoutDashboard, Rocket, Settings2, Siren, Workflow } from "lucide-react";
import { cn } from "@/lib/utils";

export type PageKey =
  | "home"
  | "robot"
  | "simulation"
  | "workspace"
  | "datasets"
  | "training"
  | "deployment"
  | "settings";

interface NavItem {
  key: PageKey;
  label: string;
  icon: typeof Workflow;
  hint: string;
}

const groups: { label: string; items: NavItem[] }[] = [
  {
    label: "主流程",
    items: [
      { key: "home", label: "首页", icon: LayoutDashboard, hint: "任务工作流总览" },
      { key: "robot", label: "机器人", icon: Workflow, hint: "配置 / 连接 / 控制" },
      { key: "workspace", label: "工作台", icon: Siren, hint: "遥操作 / 录制 / 急停" },
      { key: "datasets", label: "数据采集", icon: Database, hint: "录制与 LeRobot v3" },
      { key: "training", label: "策略训练", icon: GitBranch, hint: "任务 / 曲线 / ckpt" },
      { key: "deployment", label: "部署推理", icon: Rocket, hint: "rollout / 常驻" },
    ],
  },
  {
    label: "工具",
    items: [
      { key: "simulation", label: "仿真管理", icon: Cpu, hint: "场景 / 容器 / 日志" },
      { key: "settings", label: "系统设置", icon: Settings2, hint: "机型 / Hub / 环境" },
    ],
  },
];

interface SidebarProps {
  active: PageKey;
  onNavigate: (page: PageKey) => void;
}

export function Sidebar({ active, onNavigate }: SidebarProps) {
  return (
    <aside className="fixed bottom-9 left-0 top-14 z-30 flex w-[224px] flex-col border-r border-white/10 bg-surface/70 px-3 py-4 backdrop-blur-md">
      <nav className="flex flex-col gap-4">
        {groups.map((group) => (
          <div key={group.label}>
            <p className="meta-label mb-2 px-2 uppercase tracking-widest">{group.label}</p>
            <div className="flex flex-col gap-1">
              {group.items.map(({ key, label, icon: Icon, hint }) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => onNavigate(key)}
                  className={cn(
                    "group flex w-full items-center gap-3 rounded-md px-3 py-2.5 text-left transition-all",
                    active === key
                      ? "bg-gradient-to-r from-primary/25 to-accent/10 text-white shadow-glow"
                      : "text-muted hover:bg-white/5 hover:text-white",
                  )}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span className="flex flex-col leading-tight">
                    <span className="text-[13px] font-medium">{label}</span>
                    <span className="text-[10px] text-muted/80">{hint}</span>
                  </span>
                </button>
              ))}
            </div>
          </div>
        ))}
      </nav>
      <div className="mt-auto rounded-md border border-white/10 bg-black/20 p-3">
        <p className="meta-label">当前控制链路</p>
        <p className="mt-1 text-xs leading-relaxed text-cyan-300">
          RME Gateway → bridge → robot / sim
        </p>
        <p className="mt-2 text-[10px] leading-relaxed text-muted">
          真机与仿真通过同一套 Gateway API 接入。
        </p>
      </div>
    </aside>
  );
}
