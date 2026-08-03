/** Auth calls, all through `apiFetch` (AGENTS §8: no component talks to the network itself). */

import { apiFetch, clearSession, storeSession } from "@/lib/api";
import type { CurrentUser, LoginResponse } from "@/types/auth";

export async function login(email: string, password: string): Promise<LoginResponse> {
  const { data } = await apiFetch<LoginResponse>("/auth/login", {
    method: "POST",
    body: { email, password },
    // No session exists yet, so a 401 here is bad credentials — not an expired token to refresh.
    skipAuthRefresh: true,
  });
  storeSession({ accessToken: data.access_token, refreshToken: data.refresh_token });
  return data;
}

export async function fetchCurrentUser(): Promise<CurrentUser> {
  const { data } = await apiFetch<CurrentUser>("/auth/me");
  return data;
}

export function logout(): void {
  // Local only: the MVP has no token revocation endpoint, so the honest scope of "logout" is
  // this browser. Worth revisiting alongside SSO/2FA (15 §5).
  clearSession();
}
