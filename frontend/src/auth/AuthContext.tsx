import { createContext, useContext, useState, type ReactNode } from "react";
import { apiRequest, loadStoredSession, saveStoredSession } from "../api/client";
import type { AuthSession } from "../types";

interface AuthContextValue {
  session: AuthSession | null;
  login: (cpf: string, password: string) => Promise<AuthSession>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<AuthSession | null>(() => loadStoredSession());

  const login = async (cpf: string, password: string): Promise<AuthSession> => {
    const data = await apiRequest<AuthSession>(
      "/auth/login",
      {
        method: "POST",
        body: JSON.stringify({ cpf, password })
      },
      false
    );
    saveStoredSession(data);
    setSession(data);
    return data;
  };

  const logout = () => {
    const refreshToken = session?.refresh_token;
    if (refreshToken) {
      void apiRequest(
        "/auth/logout",
        {
          method: "POST",
          body: JSON.stringify({ refresh_token: refreshToken })
        },
        false
      ).catch(() => undefined);
    }
    saveStoredSession(null);
    setSession(null);
  };

  return (
    <AuthContext.Provider value={{ session, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth deve ser usado dentro de AuthProvider");
  }
  return ctx;
}
