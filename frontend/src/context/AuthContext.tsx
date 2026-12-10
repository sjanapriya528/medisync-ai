import React, { createContext, useContext, useState } from "react";
import { api } from "../api/client";

interface AuthContextValue {
  apiKey: string | null;
  actor: string | null;
  signIn: (key: string) => Promise<void>;
  signInAsDemo: () => Promise<void>;
  signOut: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  // Held strictly in React memory (never persisted to localStorage)
  const [apiKey, setApiKey] = useState<string | null>(null);
  const [actor, setActor] = useState<string | null>(null);

  const signIn = async (key: string) => {
    const trimmed = key.trim();
    const who = await api.whoami(trimmed);
    setApiKey(trimmed);
    setActor(who.actor);
  };

  const signInAsDemo = async () => {
    const creds = await api.demoCredentials();
    const who = await api.whoami(creds.operator_api_key);
    setApiKey(creds.operator_api_key);
    setActor(who.actor);
  };

  const signOut = () => {
    setApiKey(null);
    setActor(null);
  };

  return (
    <AuthContext.Provider value={{ apiKey, actor, signIn, signInAsDemo, signOut }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}
