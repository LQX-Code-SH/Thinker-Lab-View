import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/apiClient";
import { DEFAULT_PROFILE } from "@/lib/robotRegistry";
import type { RobotProfile } from "@/lib/types";

export function useRobotProfiles() {
  const query = useQuery({
    queryKey: ["robot-profiles"],
    queryFn: () => api.get<RobotProfile[]>("/rme/profiles"),
    staleTime: 60_000,
  });

  return {
    ...query,
    profiles: query.data && query.data.length > 0 ? query.data : [DEFAULT_PROFILE],
  };
}
