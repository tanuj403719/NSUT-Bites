// Public, non-secret settings bundled into the browser app (from VITE_* variables; see .env.example).

// Reads a VITE_ value, falling back to a default when it is missing or empty.
function readEnv(name: string, fallback: string): string {
  const value = (import.meta.env as Record<string, string | undefined>)[name];
  return value && value.trim() !== "" ? value.trim() : fallback;
}

// Reads a VITE_ value as a number, falling back when it is missing or not a number.
function readNumber(name: string, fallback: number): number {
  const parsed = Number(readEnv(name, String(fallback)));
  return Number.isFinite(parsed) ? parsed : fallback;
}

export const env = {
  /** The campus this frontend serves; registration always sends it. */
  campusSlug: readEnv("VITE_CAMPUS_SLUG", "nsut"),
  /** Display label only. The backend's /users/me returns campus_id, not a name, so this comes from config. */
  campusLabel: readEnv("VITE_CAMPUS_LABEL", "NSUT, Dwarka"),
  /** Approximate campus coordinate used only as the search location for Swiggy discovery. */
  discoveryLatitude: readNumber("VITE_DISCOVERY_LATITUDE", 28.609),
  discoveryLongitude: readNumber("VITE_DISCOVERY_LONGITUDE", 77.035),
  /** All API calls go to the same origin; the Vite proxy forwards /api to the backend. */
  apiBaseUrl: "/api/v1",
  timezone: "Asia/Kolkata",
} as const;
