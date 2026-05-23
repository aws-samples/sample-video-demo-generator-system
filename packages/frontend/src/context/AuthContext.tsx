import { createContext, useState, useCallback, useEffect, type ReactNode } from "react";
import api from "../api/client";

export interface AuthContextValue {
  isAuthenticated: boolean;
  apiKey: string | null;
  login: (key: string) => Promise<void>;
  logout: () => void;
}

export const AuthContext = createContext<AuthContextValue>({
  isAuthenticated: false,
  apiKey: null,
  login: async () => {},
  logout: () => {},
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [apiKey, setApiKey] = useState<string | null>(() => localStorage.getItem("apiKey"));

  const isAuthenticated = !!apiKey;

  useEffect(() => {
    if (apiKey) localStorage.setItem("apiKey", apiKey);
    else localStorage.removeItem("apiKey");
  }, [apiKey]);

  const login = useCallback(async (key: string) => {
    // Validate key by calling health endpoint
    const resp = await api.get("/health", { headers: { "x-api-key": key } });
    if (resp.status === 200) {
      setApiKey(key);
    }
  }, []);

  const logout = useCallback(() => {
    setApiKey(null);
  }, []);

  return (
    <AuthContext.Provider value={{ isAuthenticated, apiKey, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}
