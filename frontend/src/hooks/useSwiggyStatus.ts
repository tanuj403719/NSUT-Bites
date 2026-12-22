import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { queryKeys } from "@/config/queryKeys";
import { getSwiggyStatus } from "@/services/swiggyService";
import { clearSwiggyDataCaches } from "@/utils/swiggyCache";

// Reads the Swiggy connection status. Polls every 2s ONLY while `poll` is true (during a connection attempt).
// When the connection changes (connected <-> not connected, for example it expired), every cached answer that
// came through Swiggy is dropped, so old orders, menus and searches are never shown for a different connection.
export function useSwiggyStatus(poll = false) {
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: queryKeys.swiggyStatus,
    queryFn: getSwiggyStatus,
    staleTime: 15_000,
    refetchInterval: poll ? 2_000 : false,
    refetchIntervalInBackground: poll,
  });
  const connected = query.data?.connected;
  const previous = useRef(connected);

  useEffect(() => {
    if (previous.current !== undefined && connected !== undefined && previous.current !== connected) {
      clearSwiggyDataCaches(queryClient);
    }
    previous.current = connected;
  }, [connected, queryClient]);

  return query;
}
