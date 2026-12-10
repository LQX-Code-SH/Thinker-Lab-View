import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Bot, Cable, Cpu, Database, GitBranch, Plus, Rocket, ShieldCheck, Workflow } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { PageKey } from "@/components/layout/Sidebar";
import { useRmeGatewayConfig } from "@/hooks/useRmeGatewayConfig";
import { useRobotRegistry } from "@/hooks/useRobotRegistry";
import { api } from "@/lib/apiClient";
import type { JobInfo, LeaseInfo, RobotStatus } from "@/lib/types";

interface HomeProps {
  robotStatus: RobotStatus;
  lease: LeaseInfo | null;
  onNavigate: (page: PageKey) => void;
}

const stages = [
  {
    key: "robot" as PageKey,
    index: "01",
    title: "机器人",
    subtitle: "添加 / 配置 / 连接 / 控制",
    description: "区分真机与仿真，绑定 RME Gateway，获取控制租约。",
    icon: Bot,
  },
  {
    key: "datasets" as PageKey,
    index: "02",
    title: "数据采集",
    subtitle: "录制与 LeRobot v3 浏览",
    description: "从 RME 状态、相机和 action echo 生成可训练数据集。",
    icon: Database,
  },
  {
    key: "training" as PageKey,
    index: "03",
    title: "策略训练",
    subtitle: "任务、曲线与 checkpoint",
    description: "选择数据集启动训练，实时查看日志、曲线和 checkpoint。",
    icon: GitBranch,
  },
  {
    key: "deployment" as PageKey,
    index: "04",
    title: "部署推理",
    subtitle: "rollout 与常驻服务",
    description: "选择 checkpoint 在真机或仿真上运行策略并监控状态。",
    icon: Rocket,
  },
];

export default function Home({ robotStatus, lease, onNavigate }: HomeProps) {
  const { robots } = useRobotRegistry();
  const { config: gatewayConfig } = useRmeGatewayConfig();
  const realCount = robots.filter((robot) => robot.target === "real").length;
  const simCount = robots.filter((robot) => robot.target === "sim").length;
  const jobsQuery = useQuery({
    queryKey: ["home-jobs"],
    queryFn: () => api.get<JobInfo[]>("/jobs"),
    staleTime: 5000,
  });
  const recentJobs = (jobsQuery.data ?? []).slice(0, 3);

  const nextStep = !robots.length
    ? { page: "robot" as PageKey, stage: "机器人配置", title: "添加第一台机器人", detail: "通过机型 Profile 创建真机或仿真机器人。" }
    : !robotStatus.connected
      ? { page: "robot" as PageKey, stage: "机器人连接", title: "检查 RME 连接", detail: "确认 Gateway 上游和 device id 正确。" }
      : !lease?.gate_allowed
        ? { page: "robot" as PageKey, stage: "控制授权", title: "获取控制租约", detail: "取得 rme_control 租约后才能下发控制。" }
        : { page: "datasets" as PageKey, stage: "数据采集", title: "开始采集数据", detail: "从 RME 状态、相机和 action echo 生成数据集。" };

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-[30px] font-semibold text-white">任务工作流</h1>
          <p className="mt-1 text-sm text-muted">
            从机器人接入到数据采集、训练和部署，按阶段推进完整闭环。
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Badge variant={gatewayConfig?.mode === "external" ? "success" : "accent"}>
            Gateway {gatewayConfig?.mode ?? "--"}
          </Badge>
          <Badge variant={robotStatus.connected ? "success" : "muted"}>
            RME {robotStatus.connected ? "在线" : "离线"}
          </Badge>
          <Badge variant={lease?.gate_allowed ? "warning" : "muted"}>
            {lease?.gate_allowed ? "控制租约已持有" : "控制租约空闲"}
          </Badge>
          <Button size="sm" variant="outline" onClick={() => onNavigate("simulation")}>
            <Cpu className="h-3.5 w-3.5" />
            仿真管理
          </Button>
        </div>
      </div>

      <Card className="border-accent/30 bg-gradient-to-r from-accent/10 via-white/[0.02] to-primary/10">
        <CardContent className="flex flex-wrap items-center justify-between gap-4 py-5">
          <div className="min-w-0">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <Badge variant="accent">当前阶段</Badge>
              <span className="text-xs text-muted">{nextStep.stage}</span>
            </div>
            <p className="text-lg font-semibold text-white">{nextStep.title}</p>
            <p className="mt-1 text-xs text-muted">{nextStep.detail}</p>
          </div>
          <Button onClick={() => onNavigate(nextStep.page)}>
            继续任务
            <ArrowRight className="h-4 w-4" />
          </Button>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Card>
          <CardContent className="flex items-center gap-3 py-4">
            <Bot className="h-5 w-5 text-accent" />
            <div>
              <p className="meta-label">已配置机器人</p>
              <p className="mt-1 text-lg font-semibold text-white">{robots.length}</p>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="flex items-center gap-3 py-4">
            <Cable className="h-5 w-5 text-accent" />
            <div>
              <p className="meta-label">真机 / 仿真</p>
              <p className="mt-1 text-lg font-semibold text-white">
                {realCount} / {simCount}
              </p>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="flex items-center gap-3 py-4">
            <ShieldCheck className="h-5 w-5 text-accent" />
            <div>
              <p className="meta-label">当前控制状态</p>
              <p className="mt-1 text-lg font-semibold text-white">{lease?.state ?? robotStatus.lease}</p>
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {stages.map(({ key, index, title, subtitle, description, icon: Icon }) => (
          <Card key={key} className="relative overflow-hidden">
            <CardHeader>
              <CardTitle className="flex items-center justify-between">
                <span className="flex items-center gap-2">
                  <span className="text-xs font-mono text-muted">{index}</span>
                  <Icon className="h-4 w-4 text-accent" />
                  {title}
                </span>
                <Badge variant={key === "robot" && robotStatus.connected ? "success" : "muted"}>
                  {key === "robot" && robotStatus.connected ? "就绪" : "进入"}
                </Badge>
              </CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              <p className="text-[13px] font-medium text-white">{subtitle}</p>
              <p className="text-xs leading-relaxed text-muted">{description}</p>
              <div className="mt-auto">
                <Button size="sm" variant="outline" onClick={() => onNavigate(key)}>
                  {key === "robot" ? "配置机器人" : "进入模块"}
                  <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center justify-between">
              <span className="flex items-center gap-2">
                <Workflow className="h-4 w-4 text-accent" />
                最近机器人
              </span>
              <Button size="sm" onClick={() => onNavigate("robot")}>
                <Plus className="h-3.5 w-3.5" />
                添加机器人
              </Button>
            </CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-2">
            {robots.length === 0 ? (
              <p className="text-xs text-muted">尚未添加机器人。请通过机型 Profile 创建真机或仿真机器人。</p>
            ) : (
              robots.slice(0, 5).map((robot) => (
                <div
                  key={robot.id}
                  className="flex items-center justify-between rounded-md border border-white/10 bg-white/[0.02] px-3 py-2"
                >
                  <div className="min-w-0">
                    <p className="truncate text-[13px] text-white">{robot.name}</p>
                    <p className="truncate font-mono text-[10px] text-muted">
                      {robot.robotId} · {robot.deviceId}
                    </p>
                  </div>
                  <div className="flex shrink-0 gap-1">
                    <Badge variant={robot.target === "real" ? "warning" : "accent"}>
                      {robot.target === "real" ? "真机" : "仿真"}
                    </Badge>
                    <Badge variant="outline">{robot.transport}</Badge>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center justify-between">
              <span className="flex items-center gap-2">
                <GitBranch className="h-4 w-4 text-accent" />
                最近任务
              </span>
              <Button size="sm" variant="outline" onClick={() => onNavigate("training")}>
                训练中心
              </Button>
            </CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-2">
            {recentJobs.length === 0 ? (
              <p className="text-xs text-muted">暂无训练任务。完成数据集采集后可在这里跟踪 Job。</p>
            ) : (
              recentJobs.map((job) => (
                <div
                  key={job.job_id}
                  className="flex items-center justify-between rounded-md border border-white/10 bg-white/[0.02] px-3 py-2"
                >
                  <div className="min-w-0">
                    <p className="truncate text-[13px] text-white">{job.dataset}</p>
                    <p className="truncate font-mono text-[10px] text-muted">
                      {job.job_id} · {job.stage}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <Badge
                      variant={
                        job.state === "succeeded"
                          ? "success"
                          : job.state === "failed"
                            ? "danger"
                            : job.state === "running"
                              ? "accent"
                              : "muted"
                      }
                    >
                      {job.state}
                    </Badge>
                    <span className="font-mono text-[10px] text-muted">
                      {Math.round(job.progress * 100)}%
                    </span>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
