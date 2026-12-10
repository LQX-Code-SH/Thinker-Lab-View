import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/apiClient";
import type { RmeGatewayConfig } from "@/lib/types";

export function useRmeGatewayConfig() {
  const query = useQuery({
    queryKey: ["rme-gateway-config"],
    queryFn: () => api.get<RmeGatewayConfig>("/rme/config"),
    staleTime: 30_000,
  });

  return { ...query, config: query.data ?? null };
}
