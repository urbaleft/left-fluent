"use client";

import React, { useEffect, useState } from "react";
import { ArrowRight, Lock } from "lucide-react";
import {
  AUTH_CHANGE_EVENT,
  fetchDashboard,
  getStoredToken,
  loginAccount,
  quickAccessLogin,
  registerAccount,
  setStoredToken,
} from "@/lib/api/client";

export default function AuthGate({ children }: { children: React.ReactNode }) {
  const [checking, setChecking] = useState<boolean>(true);
  const [token, setToken] = useState<string | null>(null);

  // Simple 1-box mode by default; multi-user email mode tucked away cleanly
  const [viewMode, setViewMode] = useState<"pin" | "login" | "register">("pin");
  const [pinCode, setPinCode] = useState<string>("");

  const [displayName, setDisplayName] = useState<string>("");
  const [email, setEmail] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [inviteCode, setInviteCode] = useState<string>("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState<boolean>(false);

  useEffect(() => {
    const syncToken = async () => {
      const current = getStoredToken();
      if (!current) {
        setToken(null);
        setChecking(false);
        return;
      }
      try {
        await fetchDashboard(current);
        setToken(current);
      } catch {
        setStoredToken(null);
        setToken(null);
      } finally {
        setChecking(false);
      }
    };

    void syncToken();

    const onAuthChange = () => {
      setToken(getStoredToken());
    };
    window.addEventListener(AUTH_CHANGE_EVENT, onAuthChange);
    window.addEventListener("storage", onAuthChange);
    return () => {
      window.removeEventListener(AUTH_CHANGE_EVENT, onAuthChange);
      window.removeEventListener("storage", onAuthChange);
    };
  }, []);

  const handlePinSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!pinCode.trim() || submitting) {
      return;
    }
    setSubmitting(true);
    setErrorMessage(null);
    try {
      const authRes = await quickAccessLogin(pinCode.trim());
      setStoredToken(authRes.access_token);
      setToken(authRes.access_token);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Clave incorrecta.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleEmailSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setSubmitting(true);
    setErrorMessage(null);
    try {
      const authRes =
        viewMode === "register"
          ? await registerAccount({
              email: email.trim(),
              password,
              display_name: displayName.trim() || "Estudiante",
              daily_goal_minutes: 10,
              invite_code: inviteCode.trim(),
            })
          : await loginAccount({
              email: email.trim(),
              password,
            });

      setStoredToken(authRes.access_token);
      setToken(authRes.access_token);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "No se pudo entrar.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  if (checking) {
    return (
      <div className="min-h-dvh bg-obsidian-900 text-slate-100 flex items-center justify-center p-6">
        <p className="text-base text-slate-300">Cargando...</p>
      </div>
    );
  }

  if (!token) {
    return (
      <div className="min-h-dvh bg-obsidian-900 text-slate-100 flex items-center justify-center p-4 pt-safe pb-safe">
        <div className="w-full max-w-sm rounded-3xl bg-obsidian-850 border border-obsidian-700 p-7 shadow-2xl space-y-6">
          <div className="text-center space-y-2">
            <div className="w-16 h-16 mx-auto rounded-2xl bg-fluent-emerald/15 border border-fluent-emerald/40 flex items-center justify-center">
              <Lock className="w-8 h-8 text-fluent-emerald" />
            </div>
            <h1 className="text-2xl font-bold text-white pt-1">LEFT Fluent</h1>
            <p className="text-sm text-slate-300">
              {viewMode === "pin"
                ? "Escribe tu clave secreta para entrar:"
                : "Acceso con correo personal"}
            </p>
          </div>

          {viewMode === "pin" ? (
            <form onSubmit={(e) => void handlePinSubmit(e)} className="space-y-4">
              <input
                type="password"
                required
                autoFocus
                value={pinCode}
                onChange={(e) => setPinCode(e.target.value)}
                placeholder="Tu clave secreta"
                className="w-full min-h-[54px] px-4 rounded-2xl bg-obsidian-900 border border-obsidian-700 text-center text-lg font-semibold tracking-wider text-white focus:outline-none focus:border-fluent-emerald"
              />

              {errorMessage && (
                <div className="rounded-xl bg-red-500/15 border border-red-500/40 px-4 py-3 text-sm text-center text-red-200">
                  {errorMessage}
                </div>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="w-full min-h-[56px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-lg flex items-center justify-center gap-2 hover:brightness-110 transition shadow-lg shadow-fluent-emerald/25 disabled:opacity-50"
              >
                <span>{submitting ? "Entrando..." : "Entrar"}</span>
                <ArrowRight className="w-5 h-5" />
              </button>

              <button
                type="button"
                onClick={() => {
                  setViewMode("login");
                  setErrorMessage(null);
                }}
                className="w-full text-xs text-slate-400 hover:text-slate-200 pt-1"
              >
                ¿Otra persona? Entrar con correo propio
              </button>
            </form>
          ) : (
            <form onSubmit={(e) => void handleEmailSubmit(e)} className="space-y-3.5">
              {viewMode === "register" && (
                <input
                  type="text"
                  required
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Tu nombre"
                  className="w-full min-h-[48px] px-4 rounded-xl bg-obsidian-900 border border-obsidian-700 text-base text-white focus:outline-none focus:border-fluent-emerald"
                />
              )}

              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="Tu correo"
                className="w-full min-h-[48px] px-4 rounded-xl bg-obsidian-900 border border-obsidian-700 text-base text-white focus:outline-none focus:border-fluent-emerald"
              />

              <input
                type="password"
                required
                minLength={viewMode === "register" ? 8 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Contraseña (mín. 8 letras)"
                className="w-full min-h-[48px] px-4 rounded-xl bg-obsidian-900 border border-obsidian-700 text-base text-white focus:outline-none focus:border-fluent-emerald"
              />

              {viewMode === "register" && (
                <input
                  type="password"
                  required
                  value={inviteCode}
                  onChange={(e) => setInviteCode(e.target.value)}
                  placeholder="Clave secreta de invitación"
                  className="w-full min-h-[48px] px-4 rounded-xl bg-obsidian-900 border border-fluent-emerald/50 text-base text-white focus:outline-none focus:border-fluent-emerald"
                />
              )}

              {errorMessage && (
                <div className="rounded-xl bg-red-500/15 border border-red-500/40 px-4 py-3 text-xs text-red-200">
                  {errorMessage}
                </div>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="w-full min-h-[50px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-base disabled:opacity-50"
              >
                {submitting
                  ? "Entrando..."
                  : viewMode === "register"
                    ? "Crear cuenta"
                    : "Entrar"}
              </button>

              <div className="flex justify-between text-xs text-slate-400 pt-1">
                <button
                  type="button"
                  onClick={() => {
                    setViewMode("pin");
                    setErrorMessage(null);
                  }}
                  className="hover:text-white"
                >
                  ← Volver a clave rápida
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setViewMode(viewMode === "login" ? "register" : "login");
                    setErrorMessage(null);
                  }}
                  className="hover:text-white"
                >
                  {viewMode === "login" ? "Crear cuenta" : "Ya tengo cuenta"}
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
