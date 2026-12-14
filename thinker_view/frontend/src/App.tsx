import { useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { Sidebar, type PageKey } from "@/components/layout/Sidebar";
import { TopBar } from "@/components/layout/TopBar";
import { StatusBar } from "@/components/layout/StatusBar";
import { WorkflowStepper } from "@/components/layout/WorkflowStepper";
import { useSystemStatus } from "@/hooks/useSystemStatus";
import { useRobotStatus } from "@/hooks/useRobotStatus";
import { getOwnerId } from "@/lib/robotRegistry";
import { useSimulation } from "@/hooks/useSimulation";
import Home from "@/pages/Home";
import RobotSetup from "@/pages/RobotSetup";
import Simulation from "@/pages/Simulation";
import Workspace from "@/pages/Workspace";
import Datasets from "@/pages/Datasets";
import Training from "@/pages/Training";
import Deployment from "@/pages/Deployment";
import Settings from "@/pages/Settings";

const pageTitles: Record<PageKey, string> = {
  home: "首页",
  robot: "机器人工作流",
  simulation: "仿真管理",
  workspace: "RME 工作台",
  datasets: "数据集浏览",
  training: "训练中心",
  deployment: "部署推理",
  settings: "系统设置",
};

const pageComponents: Partial<Record<PageKey, React.ComponentType>> = {
  robot: RobotSetup,
  simulation: Simulation,
  workspace: Workspace,
  datasets: Datasets,
  training: Training,
  deployment: Deployment,
  settings: Settings,
};

function initialPage(): PageKey {
  const hash = window.location.hash.replace("#", "");
  return hash in pageTitles ? (hash as PageKey) : "home";
}

export default function App() {
  const [page, setPage] = useState<PageKey>(initialPage);
  const { health, system } = useSystemStatus();
  const { status, lease } = useRobotStatus();
  const { status: simulationStatus } = useSimulation();

  useEffect(() => {
    window.location.hash = page;
  }, [page]);

  useEffect(() => {
    const onHashChange = () => setPage(initialPage());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const PageComponent = pageComponents[page] ?? (() => null);
  const leaseState = lease?.state ?? status.lease;
  const ownerId = getOwnerId();
  const leaseOwnedByOther = Boolean(
    lease?.owner && lease.owner !== ownerId && ["rme_control", "deploying", "inferencing", "replaying"].includes(leaseState),
  );
  const showLeaseWarning = leaseState === "estopped" || leaseOwnedByOther;

  return (
    <div className="min-h-screen bg-background text-foreground">
      <TopBar
        title={pageTitles[page]}
        health={health}
        lease={leaseState}
        robotId={status.robot_id}
        simRobotLabel={simulationStatus?.scene_running ? simulationStatus.robot_label : undefined}
        sceneLabel={simulationStatus?.scene_running ? simulationStatus.scene_label : undefined}
        estopped={leaseState === "estopped"}
      />
      <Sidebar active={page} onNavigate={setPage} />
      {showLeaseWarning && (
        <div className="fixed left-[224px] right-0 top-14 z-20 flex items-center gap-2 border-b border-amber-400/20 bg-warning/10 px-5 py-1.5 text-xs text-amber-300">
          <AlertTriangle className="h-3.5 w-3.5" />
          {leaseState === "estopped"
            ? "急停生效，所有控制命令已被 ControlGate 阻断"
            : `当前机器人控制权由 ${lease?.owner ?? "其他客户端"} 占用，可在机器人页申请接管`}
        </div>
      )}
      <main className={`min-h-screen pl-[224px] pr-5 pt-14 pb-9 ${showLeaseWarning ? "pt-[82px]" : ""}`}>
        <div className="mx-auto max-w-[1600px] py-5">
          {page === "home" ? (
            <Home robotStatus={status} lease={lease} onNavigate={setPage} />
          ) : (
            <>
              <WorkflowStepper active={page} onNavigate={setPage} robotConnected={status.connected} />
              <PageComponent />
            </>
          )}
        </div>
      </main>
      <StatusBar system={system} version={health?.version ?? "--"} />
    </div>
  );
}
