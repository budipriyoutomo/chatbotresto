"use client";

/**
 * Holds the signed-in user for the dashboard tree.
 *
 * The identity comes from `GET /auth/me` on mount, not from decoding the JWT in the browser:
 * assignments are resolved server-side per request precisely so that revoking one takes effect
 * immediately (15 §3), and a token decoded here would show a stale scope.
 */

import { createContext, useCallback, useContext, useEffect, useState } from "react";

import { ApiError, readSession } from "@/lib/api";
import { fetchCurrentUser, logout as clearLocalSession } from "@/lib/authService";
import type { CurrentUser } from "@/types/auth";

type AuthState = {
  user: CurrentUser | null;
  status: "loading" | "authenticated" | "anonymous";
  refresh: () => Promise<void>;
  signOut: () => void;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<CurrentUser | null>(null);
  // Decided once, before the first render: with no stored token there is nothing to verify, so
  // starting at "loading" would only flash a spinner. It also keeps the effect below free of a
  // synchronous setState, which React 19 flags for cascading renders.
  const [status, setStatus] = useState<AuthState["status"]>(() =>
    readSession() ? "loading" : "anonymous",
  );

  // Every state change here happens *after* an await, which is what lets the effect below call
  // it without tripping React 19's rule against synchronous setState in an effect.
  const loadUser = useCallback(async () => {
    try {
      setUser(await fetchCurrentUser());
      setStatus("authenticated");
    } catch (error) {
      // A rejected /me means the session is unusable — drop it rather than leave the UI in a
      // half-signed-in state that fails on every subsequent call.
      if (error instanceof ApiError && error.status === 401) clearLocalSession();
      setUser(null);
      setStatus("anonymous");
    }
  }, []);

  const refresh = useCallback(async () => {
    if (!readSession()) {
      setUser(null);
      setStatus("anonymous");
      return;
    }
    await loadUser();
  }, [loadUser]);

  useEffect(() => {
    // Only when there is a session to verify; otherwise the initial state is already correct.
    //
    // The lint rule below fires on any effect that transitively reaches a setState, even when
    // every one of them happens inside a promise callback rather than synchronously — which is
    // the case here. Fetching the identity on mount is the textbook use of an effect
    // (synchronising with an external system), so the rule is silenced at this one call with
    // its reason, not switched off for the file.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (readSession()) void loadUser();
  }, [loadUser]);

  const signOut = useCallback(() => {
    clearLocalSession();
    setUser(null);
    setStatus("anonymous");
  }, []);

  return (
    <AuthContext.Provider value={{ user, status, refresh, signOut }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}
