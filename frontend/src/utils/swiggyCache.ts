import type { QueryClient } from "@tanstack/react-query";

// Query-key prefixes of every answer that came through the student's Swiggy connection: their orders and
// order details, and live restaurant searches, menus and dish searches fetched with that connection.
export const SWIGGY_DATA_PREFIXES: ReadonlyArray<readonly string[]> = [
  ["swiggy", "orders"],
  ["swiggy", "order"],
  ["restaurants"],
  ["dishes"],
];

// Removes every cached answer that came through a Swiggy connection, so nothing fetched with one Swiggy
// account (or before a reconnect or expiry) is shown afterwards. The status query itself is left alone;
// callers refresh it when they need to. (Logging out of NSUT Bites already clears the whole cache.)
export function clearSwiggyDataCaches(queryClient: QueryClient): void {
  for (const queryKey of SWIGGY_DATA_PREFIXES) {
    queryClient.removeQueries({ queryKey: [...queryKey] });
  }
}
