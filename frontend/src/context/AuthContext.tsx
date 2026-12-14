import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

import * as api from "../services/api";
import type { TokenResponse, User } from "../types/auth";

const TOKEN_KEY = "aupp-token";

interface AuthContextValue {
  user: User | null;
  /** True until a saved login has been checked with the server. */
  checking: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/**
 * Which staff member (admin) is logged in. Visitors never log in.
 * The token is kept in localStorage so a login survives a
 * page reload; on start-up it is checked with GET /api/auth/me, and an expired
 * or invalid token simply logs the user out.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    const saved = localStorage.getItem(TOKEN_KEY);
    if (!saved) {
      setChecking(false);
      return;
    }
    api.setAuthToken(saved);
    api
      .getMe()
      .then(setUser)
      .catch(() => forget())
      .finally(() => setChecking(false));
  }, []);

  function remember({ access_token, user: loggedIn }: TokenResponse) {
    localStorage.setItem(TOKEN_KEY, access_token);
    api.setAuthToken(access_token);
    setUser(loggedIn);
  }

  function forget() {
    localStorage.removeItem(TOKEN_KEY);
    api.setAuthToken(null);
    setUser(null);
  }

  const value: AuthContextValue = {
    user,
    checking,
    login: async (email, password) => remember(await api.login(email, password)),
    logout: forget,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
