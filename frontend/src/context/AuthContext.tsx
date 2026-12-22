import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { env } from "@/config/env";
import { queryKeys } from "@/config/queryKeys";
import { setUnauthorizedHandler } from "@/services/apiClient";
import * as authService from "@/services/authService";
import { clearSession, readSession, saveSession, type StoredSession } from "@/services/session";
import type { RegisterChallengeResponse, UserResponse } from "@/types/api";
import { toApiError, type ApiError } from "@/utils/errors";
import { resetSwiggyCooldown } from "@/utils/swiggyCooldown";

export type SessionEndReason = "expired" | "logged-out" | null;

interface AuthContextValue {
  status: "anonymous" | "loading" | "authenticated";
  user: UserResponse | null;
  isOperator: boolean;
  endReason: SessionEndReason;
  /** Set when the profile could not be loaded for a reason other than an expired session. */
  profileError: ApiError | null;
  retryProfile: () => void;
  login: (email: string, password: string) => Promise<UserResponse>;
  /** Sign-up step 1: emails a code. No account and no session yet. */
  startRegistration: (fullName: string, email: string, password: string) => Promise<RegisterChallengeResponse>;
  /** Emails a replacement code for the same sign-up. */
  resendRegistrationCode: (challengeId: string) => Promise<RegisterChallengeResponse>;
  /** Sign-up step 2: a correct code creates the verified account and logs in. */
  completeRegistration: (challengeId: string, otp: string) => Promise<UserResponse>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);
const OPERATOR_ROLES = new Set(["operator", "admin"]);

// Provides the logged-in session to the whole app and keeps private cached data scoped to it.
export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [session, setSession] = useState<StoredSession | null>(() => readSession());
  const [endReason, setEndReason] = useState<SessionEndReason>(null);

  // Ends the session: forgets the token and clears EVERY cached query, so no private data stays in memory.
  const endSession = useCallback(
    (reason: Exclude<SessionEndReason, null>) => {
      clearSession();
      queryClient.clear();
      resetSwiggyCooldown();
      setSession(null);
      setEndReason(reason);
    },
    [queryClient],
  );

  // A 401 from any authenticated request means the token is no longer valid.
  useEffect(() => {
    setUnauthorizedHandler(() => endSession("expired"));
    return () => setUnauthorizedHandler(null);
  }, [endSession]);

  // Logs out exactly when the token expires, even if no request is made at that moment.
  useEffect(() => {
    if (!session) return;
    const timer = window.setTimeout(() => endSession("expired"), Math.max(0, session.expiresAt - Date.now()));
    return () => window.clearTimeout(timer);
  }, [session, endSession]);

  const meQuery = useQuery({
    queryKey: queryKeys.me,
    queryFn: authService.getMe,
    enabled: session !== null,
    staleTime: 5 * 60_000,
  });

  // Logs in, starts a fresh cache for this account and loads the profile before resolving.
  const login = useCallback(
    async (email: string, password: string) => {
      const token = await authService.login({ email: email.trim(), password });
      queryClient.clear();
      const saved = saveSession(token.access_token, token.expires_in);
      setEndReason(null);
      const user = await queryClient.fetchQuery({ queryKey: queryKeys.me, queryFn: authService.getMe });
      setSession(saved);
      return user;
    },
    [queryClient],
  );

  // Sign-up step 1 on the configured campus. The password goes only to the backend (never to browser storage).
  const startRegistration = useCallback(
    (fullName: string, email: string, password: string) =>
      authService.startRegistration({ full_name: fullName.trim(), email: email.trim(), password, campus_slug: env.campusSlug }),
    [],
  );

  // Asks for a replacement code for the same sign-up.
  const resendRegistrationCode = useCallback((challengeId: string) => authService.resendRegistrationCode(challengeId), []);

  // Sign-up step 2: verifies the code; the backend creates the account and returns a normal access token,
  // which starts the session exactly like a login (fresh cache, profile known before resolving).
  const completeRegistration = useCallback(
    async (challengeId: string, otp: string) => {
      const result = await authService.verifyRegistration({ challenge_id: challengeId, otp });
      queryClient.clear();
      const saved = saveSession(result.access_token, result.expires_in);
      setEndReason(null);
      queryClient.setQueryData(queryKeys.me, result.user);
      setSession(saved);
      return result.user;
    },
    [queryClient],
  );

  // Logs out on request.
  const logout = useCallback(() => endSession("logged-out"), [endSession]);

  const value = useMemo<AuthContextValue>(() => {
    const user = session ? (meQuery.data ?? null) : null;
    const status = !session ? "anonymous" : user ? "authenticated" : "loading";
    const profileError = session && !user && meQuery.isError ? toApiError(meQuery.error) : null;
    return {
      status, user, isOperator: Boolean(user && OPERATOR_ROLES.has(user.role)), endReason, profileError,
      retryProfile: () => void meQuery.refetch(), login, startRegistration, resendRegistrationCode, completeRegistration, logout,
    };
  }, [session, meQuery, endReason, login, startRegistration, resendRegistrationCode, completeRegistration, logout]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// Reads the auth context (must be used inside <AuthProvider>).
// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}
