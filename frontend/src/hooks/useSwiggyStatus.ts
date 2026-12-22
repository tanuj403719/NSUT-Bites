import { useQuery } from "@tanstack/react-query";
import { queryKeys } from "@/config/queryKeys";
import { getSwiggyStatus } from "@/services/swiggyService";

// Reads the Swiggy connection status. Polls every 2s ONLY while `poll` is true (during a connection attempt).
export function useSwiggyStatus(poll = false) {
  return useQuery({
    queryKey: queryKeys.swiggyStatus,
    queryFn: getSwiggyStatus,
    staleTime: 15_000,
    refetchInterval: poll ? 2_000 : false,
    refetchIntervalInBackground: poll,
  });
}
