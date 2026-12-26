"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { apiClient } from "./api-client";
import type { UserResponse } from "./types";

interface AuthContextValue {
  user: UserResponse | null;
  accessToken: string | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<UserResponse>;
  register: (fullName: string, email: string, password: string) => Promise<UserResponse>;
  logout: () => Promise<void>;
  clearSession: () => void;
  refreshSession: () => Promise<string | null>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function hasCsrfCookie(): boolean {
  if (typeof document === "undefined") {
    return false;
  }
  return document.cookie.split(";").some((entry) => entry.trim().startsWith("nyvanta_csrf_token="));
}

export function AuthProvider({ children }: { children: ReactNode }) {
  // Access token stays in React memory only (never localStorage/sessionStorage).
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  // Single-flight promise deduplication: concurrent callers (including React Strict Mode
  // double-mount in dev) share the exact same POST /api/v1/auth/refresh request so the
  // rotated token is never replayed.
  const refreshInFlightRef = useRef<Promise<string | null> | null>(null);

  // Monotonic generation counter: prevents a slow bootstrap/refresh response from
  // overwriting a newer login, register, logout, or clearSession transition.
  const sessionGenerationRef = useRef<number>(0);

  const refreshSession = useCallback(async (): Promise<string | null> => {
    const currentGen = sessionGenerationRef.current;
    if (refreshInFlightRef.current !== null) {
      return refreshInFlightRef.current;
    }

    let promise: Promise<string | null> | null = null;
    promise = (async (): Promise<string | null> => {
      try {
        const data = await apiClient.refresh();
        if (sessionGenerationRef.current === currentGen) {
          setAccessToken(data.access_token);
          setUser(data.user);
          return data.access_token;
        }
        return null;
      } catch {
        if (sessionGenerationRef.current === currentGen) {
          setAccessToken(null);
          setUser(null);
        }
        return null;
      } finally {
        if (refreshInFlightRef.current === promise) {
          refreshInFlightRef.current = null;
        }
      }
    })();

    refreshInFlightRef.current = promise;
    return promise;
  }, []);

  useEffect(() => {
    let mounted = true;
    const bootstrap = async () => {
      try {
        if (hasCsrfCookie()) {
          await refreshSession();
        }
      } finally {
        if (mounted) {
          setIsLoading(false);
        }
      }
    };
    void bootstrap();
    return () => {
      mounted = false;
    };
  }, [refreshSession]);

  const login = useCallback(async (email: string, password: string): Promise<UserResponse> => {
    const data = await apiClient.login({ email, password });
    sessionGenerationRef.current += 1;
    refreshInFlightRef.current = null;
    setAccessToken(data.access_token);
    setUser(data.user);
    return data.user;
  }, []);

  const register = useCallback(
    async (fullName: string, email: string, password: string): Promise<UserResponse> => {
      const data = await apiClient.register({ full_name: fullName, email, password });
      sessionGenerationRef.current += 1;
      refreshInFlightRef.current = null;
      setAccessToken(data.access_token);
      setUser(data.user);
      return data.user;
    },
    []
  );

  const clearSession = useCallback((): void => {
    sessionGenerationRef.current += 1;
    refreshInFlightRef.current = null;
    setAccessToken(null);
    setUser(null);
  }, []);

  const logout = useCallback(async (): Promise<void> => {
    // Call server FIRST; do NOT falsely clear local state if server revocation fails
    // with 403/5xx while the HttpOnly refresh cookie may still remain active.
    await apiClient.logout(accessToken);
    sessionGenerationRef.current += 1;
    refreshInFlightRef.current = null;
    setAccessToken(null);
    setUser(null);
  }, [accessToken]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      accessToken,
      isLoading,
      login,
      register,
      logout,
      clearSession,
      refreshSession,
    }),
    [user, accessToken, isLoading, login, register, logout, clearSession, refreshSession]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider.");
  }
  return ctx;
}
