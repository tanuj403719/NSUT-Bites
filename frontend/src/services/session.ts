// The NSUT Bites login token for THIS browser-tab session (sessionStorage: gone when the tab closes).
// No Swiggy token is ever stored in the browser.

const STORAGE_KEY = "nsut-bites.session";

export interface StoredSession {
  token: string;
  expiresAt: number; // epoch milliseconds
}

// Reads the saved session, or null when there is none or it has already expired.
export function readSession(): StoredSession | null {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as StoredSession;
    if (typeof parsed.token !== "string" || typeof parsed.expiresAt !== "number") return null;
    return parsed.expiresAt > Date.now() ? parsed : null;
  } catch {
    return null;
  }
}

// Saves a new token with its expiry time (expires_in is in seconds).
export function saveSession(token: string, expiresInSeconds: number): StoredSession {
  const session = { token, expiresAt: Date.now() + expiresInSeconds * 1000 };
  sessionStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  return session;
}

// Removes the saved token (logout or expiry).
export function clearSession(): void {
  sessionStorage.removeItem(STORAGE_KEY);
}
