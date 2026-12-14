import { useCallback, useEffect, useState, type ReactNode } from "react";
import { apiFetch, getStoredToken, setStoredToken } from "../lib/api";
import type { UserSummary } from "../types/api";
import { AuthContext } from "./auth-context";

const STAFF_ROLES = new Set(["ADMIN", "OPERATIONS", "PORTFOLIO_MANAGER", "COMPLIANCE"]);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserSummary | null>(null);
  const [loading, setLoading] = useState(Boolean(getStoredToken()));

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setLoading(false);
      return;
    }
    apiFetch<UserSummary>("/auth/me")
      .then((u) => setUser(u))
      .catch(() => {
        setStoredToken(null);
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await apiFetch<{ access_token: string; user: UserSummary }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setStoredToken(res.access_token);
    setUser(res.user);
    return res.user;
  }, []);

  const logout = useCallback(() => {
    setStoredToken(null);
    setUser(null);
  }, []);

  const isStaff = Boolean(user?.roles.some((r) => STAFF_ROLES.has(r)));
  const hasRole = useCallback(
    (roles: string[]) => Boolean(user?.roles.some((r) => roles.includes(r))),
    [user]
  );

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, isStaff, hasRole }}>
      {children}
    </AuthContext.Provider>
  );
}
