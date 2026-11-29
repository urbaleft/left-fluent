"use client";

import React, { useEffect, useState } from "react";
import { Lock, LogIn, ShieldCheck, UserPlus } from "lucide-react";
import {
  AUTH_CHANGE_EVENT,
  fetchAccessPolicy,
  fetchDashboard,
  getStoredToken,
  loginAccount,
  registerAccount,
  setStoredToken,
} from "@/lib/api/client";

export default function AuthGate({ children }: { children: React.ReactNode }) {
  const [checking, setChecking] = useState<boolean>(true);
  const [token, setToken] = useState<string | null>(null);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [inviteRequired, setInviteRequired] = useState<boolean>(true);

  const [displayName, setDisplayName] = useState<string>("");
  const [email, setEmail] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [inviteCode, setInviteCode] = useState<string>("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState<boolean>(false);

  useEffect(() => {
    void (async () => {
      try {
        const policy = await fetchAccessPolicy();
        setInviteRequired(policy.invite_code_required);
      } catch {
        setInviteRequired(true);
      }
    })();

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

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setSubmitting(true);
    setErrorMessage(null);
    try {
      const authRes =
        mode === "register"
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
      const raw = err instanceof Error ? err.message : "No se pudo iniciar sesión.";
      if (raw.toLowerCase().includes("invalid email or password")) {
        setErrorMessage("Correo o contraseña incorrectos. Si es tu primera vez, toca arriba «Crear mi cuenta».");
      } else {
        setErrorMessage(raw);
      }
    } finally {
      setSubmitting(false);
    }
  };

  if (checking) {
    return (
      <div className="min-h-dvh bg-obsidian-900 text-slate-100 flex items-center justify-center p-6">
        <div className="text-center space-y-3">
          <div className="w-12 h-12 mx-auto rounded-2xl bg-obsidian-800 border border-obsidian-700 flex items-center justify-center font-bold text-lg">
            <span className="text-white">L</span>
            <span className="text-fluent-emerald">F</span>
          </div>
          <p className="text-sm text-slate-300">Abriendo tu espacio privado...</p>
        </div>
      </div>
    );
  }

  if (!token) {
    return (
      <div className="min-h-dvh bg-obsidian-900 text-slate-100 flex items-center justify-center p-4 pt-safe pb-safe">
        <div className="w-full max-w-md rounded-3xl bg-obsidian-850 border border-obsidian-700 p-6 sm:p-8 shadow-2xl space-y-6">
          <div className="text-center space-y-2">
            <div className="w-14 h-14 mx-auto rounded-2xl bg-obsidian-800 border border-fluent-emerald/40 flex items-center justify-center font-bold text-xl shadow-lg shadow-fluent-emerald/10">
              <span className="text-white">L</span>
              <span className="text-fluent-emerald">F</span>
            </div>
            <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-fluent-emerald/15 border border-fluent-emerald/30 text-fluent-emerald text-xs font-medium">
              <Lock className="w-3.5 h-3.5" />
              <span>Acceso Privado Protegido</span>
            </div>
            <h1 className="text-2xl font-bold text-white pt-1">LEFT Fluent</h1>
            <p className="text-sm text-slate-300 leading-relaxed">
              Aprende inglés paso a paso a tu propio ritmo, con audio real y explicaciones claras en español.
            </p>
          </div>

          <div className="grid grid-cols-2 gap-2 p-1 rounded-2xl bg-obsidian-900 border border-obsidian-700">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setErrorMessage(null);
              }}
              className={`min-h-[44px] rounded-xl text-xs sm:text-sm font-semibold flex items-center justify-center gap-1.5 transition ${
                mode === "login"
                  ? "bg-fluent-emerald text-obsidian-950 shadow"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              <LogIn className="w-4 h-4" />
              <span>Ya tengo cuenta</span>
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setErrorMessage(null);
              }}
              className={`min-h-[44px] rounded-xl text-xs sm:text-sm font-semibold flex items-center justify-center gap-1.5 transition ${
                mode === "register"
                  ? "bg-fluent-emerald text-obsidian-950 shadow"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              <UserPlus className="w-4 h-4" />
              <span>Crear mi cuenta</span>
            </button>
          </div>

          <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
            {mode === "register" && (
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1.5">
                  ¿Cómo te llamas?
                </label>
                <input
                  type="text"
                  required
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Ej: Luis"
                  className="w-full min-h-[48px] px-4 rounded-xl bg-obsidian-900 border border-obsidian-700 text-base text-white focus:outline-none focus:border-fluent-emerald"
                />
              </div>
            )}

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">
                Tu correo electrónico
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="tucorreo@ejemplo.com"
                className="w-full min-h-[48px] px-4 rounded-xl bg-obsidian-900 border border-obsidian-700 text-base text-white focus:outline-none focus:border-fluent-emerald"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">
                {mode === "register"
                  ? "Crea una contraseña (mínimo 8 letras o números)"
                  : "Tu contraseña"}
              </label>
              <input
                type="password"
                required
                minLength={mode === "register" ? 8 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full min-h-[48px] px-4 rounded-xl bg-obsidian-900 border border-obsidian-700 text-base text-white focus:outline-none focus:border-fluent-emerald"
              />
            </div>

            {mode === "register" && inviteRequired && (
              <div>
                <label className="block text-xs font-medium text-fluent-emerald mb-1.5 flex items-center gap-1.5">
                  <ShieldCheck className="w-4 h-4" />
                  <span>Código de Acceso Privado</span>
                </label>
                <input
                  type="password"
                  required
                  value={inviteCode}
                  onChange={(e) => setInviteCode(e.target.value)}
                  placeholder="Escribe tu código privado"
                  className="w-full min-h-[48px] px-4 rounded-xl bg-obsidian-900 border border-fluent-emerald/50 text-base text-white focus:outline-none focus:border-fluent-emerald"
                />
                <p className="text-[11px] text-slate-400 mt-1">
                  Impide que desconocidos creen cuentas en tu aplicación.
                </p>
              </div>
            )}

            {errorMessage && (
              <div className="rounded-xl bg-red-500/15 border border-red-500/40 px-4 py-3 text-xs text-red-200 leading-relaxed">
                {errorMessage}
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full min-h-[52px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-base hover:brightness-110 transition shadow-lg shadow-fluent-emerald/20 disabled:opacity-50"
            >
              {submitting
                ? "Entrando..."
                : mode === "register"
                  ? "Crear mi cuenta y entrar"
                  : "Entrar ahora"}
            </button>
          </form>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
