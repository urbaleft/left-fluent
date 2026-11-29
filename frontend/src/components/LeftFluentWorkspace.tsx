"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Clock,
  Flame,
  Keyboard,
  Layers,
  LogIn,
  LogOut,
  Mic,
  Monitor,
  PenTool,
  Play,
  ShieldCheck,
  Smartphone,
  Sparkles,
  Tablet,
  Zap,
} from "lucide-react";
import ElasticSessionPlayer from "@/components/player/ElasticSessionPlayer";
import {
  buildPreviewDashboard,
  buildPreviewPracticeNode,
  buildPreviewSessionPlan,
  fetchDashboard,
  fetchNodeSummaries,
  fetchPracticeNode,
  getStoredToken,
  loginAccount,
  registerAccount,
  requestSessionPlan,
  setStoredToken,
} from "@/lib/api/client";
import { unlockIosAudioContext } from "@/lib/audio/ios-audio-unlock";
import type {
  CEFRLevel,
  CurriculumNode,
  DashboardResponse,
  NodeSummary,
  SessionPlanResponse,
  SkillVector,
} from "@/types/api";

type LayoutOverride = "auto" | "mobile" | "tablet" | "desktop";

const CEFR_BANDS: ReadonlyArray<CEFRLevel> = ["A1", "A2", "B1", "B2", "C1", "C2"];

const SKILL_LABELS: ReadonlyArray<{
  key: "listening" | "speaking" | "writing" | "grammar" | "lexical_range";
  label: string;
}> = [
  { key: "speaking", label: "Speaking Viva" },
  { key: "writing", label: "Escritura 3 Capas" },
  { key: "listening", label: "Listening Nativo" },
  { key: "lexical_range", label: "Rango Léxico" },
  { key: "grammar", label: "Precisión Sintáctica" },
];

export default function LeftFluentWorkspace() {
  const [token, setToken] = useState<string | null>(null);
  const [dashboard, setDashboard] = useState<DashboardResponse>(() =>
    buildPreviewDashboard(),
  );
  const [plan, setPlan] = useState<SessionPlanResponse>(() =>
    buildPreviewSessionPlan(10),
  );
  const [selectedMinutes, setSelectedMinutes] = useState<number>(10);
  const [layoutOverride, setLayoutOverride] = useState<LayoutOverride>("auto");
  const [audioState, setAudioState] = useState<string>("standby");
  const [activeMobileTab, setActiveMobileTab] = useState<
    "session" | "catalog" | "vectors"
  >("session");

  // Curriculum catalog & Interactive Player state
  const [catalogNodes, setCatalogNodes] = useState<NodeSummary[]>([]);
  const [selectedCefrFilter, setSelectedCefrFilter] = useState<CEFRLevel>("B2");
  const [activePlayerNode, setActivePlayerNode] =
    useState<CurriculumNode | null>(null);

  // Auth modal state
  const [authOpen, setAuthOpen] = useState<boolean>(false);
  const [authMode, setAuthMode] = useState<"login" | "register">("register");
  const [email, setEmail] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [displayName, setDisplayName] = useState<string>("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);

  const loadPlan = useCallback(
    async (minutes: number, activeJwt: string | null) => {
      setSelectedMinutes(minutes);
      if (!activeJwt) {
        setPlan(buildPreviewSessionPlan(minutes));
        return;
      }
      try {
        const remotePlan = await requestSessionPlan(minutes, activeJwt);
        setPlan(remotePlan);
      } catch {
        setPlan(buildPreviewSessionPlan(minutes));
      }
    },
    [],
  );

  // Load 36-node catalog summaries from backend if reachable
  useEffect(() => {
    void (async () => {
      try {
        const nodes = await fetchNodeSummaries();
        setCatalogNodes(nodes);
      } catch {
        setCatalogNodes([]);
      }
    })();
  }, []);

  useEffect(() => {
    const existing = getStoredToken();
    if (!existing) {
      return;
    }
    setToken(existing);
    void (async () => {
      try {
        const [dash, sessionPlan] = await Promise.all([
          fetchDashboard(existing),
          requestSessionPlan(10, existing),
        ]);
        setDashboard(dash);
        setPlan(sessionPlan);
        setSelectedCefrFilter(dash.skill_vector.cefr_level);
      } catch {
        setStoredToken(null);
        setToken(null);
      }
    })();
  }, []);

  const launchInteractivePlayer = useCallback(
    async (slugOverride?: string) => {
      const state = await unlockIosAudioContext();
      setAudioState(state);

      const candidateSlug =
        slugOverride ??
        plan.blocks.find((b) => Boolean(b.node_slug))?.node_slug ??
        "b2-speaking-scope-negotiation-03";

      try {
        const detail = await fetchPracticeNode(candidateSlug);
        setActivePlayerNode(detail.node);
      } catch {
        setActivePlayerNode(buildPreviewPracticeNode());
      }
    },
    [plan.blocks],
  );

  const handlePlayerExit = useCallback(
    (updatedSkillVector?: SkillVector) => {
      setActivePlayerNode(null);
      if (updatedSkillVector) {
        setDashboard((prev) => ({
          ...prev,
          skill_vector: updatedSkillVector,
        }));
      }
      if (token) {
        void (async () => {
          try {
            const freshDash = await fetchDashboard(token);
            setDashboard(freshDash);
          } catch {
            // Keep optimistic vector
          }
        })();
      }
    },
    [token],
  );

  // Desktop global keyboard shortcuts when on dashboard (`1-4` elastic modes, `Enter` start session, `Esc` close)
  useEffect(() => {
    if (activePlayerNode) {
      return;
    }
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable)
      ) {
        return;
      }

      if (event.key === "1") {
        void loadPlan(5, token);
      } else if (event.key === "2") {
        void loadPlan(10, token);
      } else if (event.key === "3") {
        void loadPlan(20, token);
      } else if (event.key === "4") {
        void loadPlan(1, token);
      } else if (event.code === "Space") {
        event.preventDefault();
        void launchInteractivePlayer();
      } else if (event.key === "Escape") {
        setAuthOpen(false);
        setStatusMessage(null);
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activePlayerNode, launchInteractivePlayer, loadPlan, token]);

  const handleAuthSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setIsLoading(true);
    setStatusMessage(null);
    try {
      const authRes =
        authMode === "register"
          ? await registerAccount({
              email,
              password,
              display_name: displayName || "Ejecutivo LEFT",
              daily_goal_minutes: 10,
            })
          : await loginAccount({ email, password });

      setStoredToken(authRes.access_token);
      setToken(authRes.access_token);
      const [freshDash, freshPlan, freshCatalog] = await Promise.all([
        fetchDashboard(authRes.access_token),
        requestSessionPlan(selectedMinutes, authRes.access_token),
        fetchNodeSummaries().catch(() => []),
      ]);
      setDashboard(freshDash);
      setPlan(freshPlan);
      if (freshCatalog.length > 0) {
        setCatalogNodes(freshCatalog);
      }
      setAuthOpen(false);
      setStatusMessage(
        `Sesión sincronizada con PostgreSQL (${authRes.user.email}).`,
      );
    } catch (err) {
      setStatusMessage(
        err instanceof Error
          ? err.message
          : "No fue posible conectar con /backend.",
      );
    } finally {
      setIsLoading(false);
    }
  };

  const handleLogout = () => {
    setStoredToken(null);
    setToken(null);
    setDashboard(buildPreviewDashboard());
    setPlan(buildPreviewSessionPlan(selectedMinutes));
    setStatusMessage("Sesión cerrada. Mostrando vista previa local en 0 ms.");
  };

  // Render full-screen Interactive Elastic Session Player when active
  if (activePlayerNode) {
    return (
      <ElasticSessionPlayer
        node={activePlayerNode}
        initialMode={plan.session_mode}
        token={token}
        onExit={handlePlayerExit}
      />
    );
  }

  const formatSeconds = (sec: number): string => {
    const mins = sec / 60;
    return Number.isInteger(mins) ? `${mins} min` : `${mins.toFixed(1)} min`;
  };

  const filteredCatalog = catalogNodes.filter(
    (n) => n.cefr_level === selectedCefrFilter,
  );

  const mobileClasses =
    layoutOverride === "auto"
      ? "block md:hidden"
      : layoutOverride === "mobile"
        ? "block max-w-md mx-auto border-x border-obsidian-700"
        : "hidden";

  const tabletClasses =
    layoutOverride === "auto"
      ? "hidden md:grid xl:hidden"
      : layoutOverride === "tablet"
        ? "grid max-w-5xl mx-auto"
        : "hidden";

  const desktopClasses =
    layoutOverride === "auto"
      ? "hidden xl:grid"
      : layoutOverride === "desktop"
        ? "grid"
        : "hidden";

  const ElasticSelector = (
    <div className="flex flex-wrap items-center gap-2">
      {[
        { mins: 5, label: "Exprés 5m", shortcut: "1" },
        { mins: 10, label: "Estándar 10m", shortcut: "2" },
        { mins: 20, label: "Inmersión 20m+", shortcut: "3" },
      ].map((opt) => {
        const active = selectedMinutes === opt.mins;
        return (
          <button
            key={opt.mins}
            type="button"
            onClick={() => void loadPlan(opt.mins, token)}
            className={`min-h-[48px] px-4 rounded-xl text-sm font-medium transition-all flex items-center gap-2 ${
              active
                ? "bg-fluent-emerald text-obsidian-950 font-semibold shadow-lg shadow-fluent-emerald/20"
                : "bg-obsidian-800 text-slate-300 hover:bg-obsidian-700 border border-obsidian-700"
            }`}
          >
            <Clock className="w-4 h-4" />
            <span>{opt.label}</span>
            <kbd className="hidden xl:inline-block text-[11px] px-1.5 py-0.5 rounded bg-black/20">
              {opt.shortcut}
            </kbd>
          </button>
        );
      })}

      <button
        type="button"
        onClick={() => void loadPlan(1, token)}
        className={`min-h-[48px] px-3.5 rounded-xl text-xs font-medium transition-all border ${
          selectedMinutes === 1
            ? "bg-fluent-amber/20 border-fluent-amber text-fluent-amber"
            : "bg-obsidian-850 border-obsidian-700 text-slate-300 hover:border-fluent-amber/60"
        }`}
      >
        Cerrar en 1 min
      </button>
    </div>
  );

  const CurriculumCatalogPicker = (
    <div className="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-3.5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <BookOpen className="w-4 h-4 text-fluent-emerald" />
          <h3 className="text-sm font-semibold text-white">
            Escalera Curricular 0 ms (A1 → C2)
          </h3>
        </div>
        <span className="text-[11px] font-mono text-slate-400">
          {catalogNodes.length > 0 ? `${catalogNodes.length} nodos` : "Preview"}
        </span>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {CEFR_BANDS.map((band) => (
          <button
            key={band}
            type="button"
            onClick={() => setSelectedCefrFilter(band)}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
              selectedCefrFilter === band
                ? "bg-fluent-indigo text-white"
                : "bg-obsidian-900 text-slate-400 hover:text-white border border-obsidian-800"
            }`}
          >
            {band}
          </button>
        ))}
      </div>

      {filteredCatalog.length > 0 ? (
        <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
          {filteredCatalog.map((n) => (
            <button
              key={n.node_slug}
              type="button"
              onClick={() => void launchInteractivePlayer(n.node_slug)}
              className="w-full text-left rounded-xl bg-obsidian-900 hover:bg-obsidian-800 border border-obsidian-800 p-3 transition flex items-center justify-between gap-3"
            >
              <div>
                <p className="text-xs font-semibold text-white">{n.title}</p>
                <p className="text-[11px] text-slate-400">
                  {n.skill_focus} · {n.exercise_count} micro-ejercicios
                </p>
              </div>
              <Play className="w-4 h-4 text-fluent-emerald shrink-0" />
            </button>
          ))}
        </div>
      ) : (
        <button
          type="button"
          onClick={() => void launchInteractivePlayer()}
          className="w-full text-left rounded-xl bg-obsidian-900 hover:bg-obsidian-800 border border-obsidian-800 p-3.5 transition flex items-center justify-between gap-3"
        >
          <div>
            <p className="text-xs font-semibold text-white">
              Probar Reproductor Interactivo (5 Tipos de Ejercicio)
            </p>
            <p className="text-[11px] text-slate-400">
              Choice · Bridge · Listening Cloze · Rewrite · Active Recall
            </p>
          </div>
          <Play className="w-4 h-4 text-fluent-emerald shrink-0" />
        </button>
      )}
    </div>
  );

  const SkillVectorsCard = (
    <div className="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-xs uppercase tracking-wider text-slate-400">
            Vector Psicométrico (0..1000)
          </p>
          <h3 className="text-lg font-semibold text-white">
            Nivel Consolidado {dashboard.skill_vector.cefr_level}
          </h3>
        </div>
        <span className="px-3 py-1 rounded-full text-xs font-semibold bg-fluent-indigo/20 text-indigo-300 border border-fluent-indigo/40">
          Foco: {plan.weakest_skill_focus}
        </span>
      </div>

      <div className="space-y-3">
        {SKILL_LABELS.map(({ key, label }) => {
          const val = dashboard.skill_vector[key];
          const pct = Math.min(100, Math.max(4, Math.round(val / 10)));
          return (
            <div key={key} className="space-y-1">
              <div className="flex justify-between text-xs">
                <span className="text-slate-300">{label}</span>
                <span className="font-mono text-slate-400">{val} / 1000</span>
              </div>
              <div className="h-2 rounded-full bg-obsidian-950 overflow-hidden">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-fluent-indigo to-fluent-emerald transition-all duration-300"
                  style={{ width: `${pct}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );

  const SessionBlocksTimeline = (
    <div className="space-y-3">
      {plan.blocks.map((block) => (
        <div
          key={block.block_order}
          className="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-4 space-y-2.5"
        >
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <span className="w-7 h-7 rounded-lg bg-obsidian-700 text-xs font-mono font-bold flex items-center justify-center text-fluent-emerald">
                0{block.block_order}
              </span>
              <div>
                <h4 className="text-sm font-semibold text-white">
                  {block.title_es}
                </h4>
                <p className="text-xs text-slate-400">
                  Eje: {block.target_skill}
                  {block.node_slug ? ` · ${block.node_slug}` : ""}
                </p>
              </div>
            </div>
            <span className="text-xs font-mono px-2.5 py-1 rounded-lg bg-obsidian-900 border border-obsidian-700 text-slate-300">
              {formatSeconds(block.allocated_seconds)}
            </span>
          </div>

          {block.items.length > 0 && (
            <div className="space-y-2 pt-1">
              {block.items.slice(0, 2).map((item, idx) => (
                <div
                  key={`${item.item_key}-${idx}`}
                  className="rounded-xl bg-obsidian-900/90 border border-obsidian-800 p-3 text-xs space-y-1"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-slate-100">
                      “{item.prompt_en}”
                    </span>
                    <span
                      className={`shrink-0 px-2 py-0.5 rounded text-[10px] uppercase font-semibold ${
                        item.zone === "consolidated"
                          ? "bg-fluent-emerald/15 text-fluent-emerald"
                          : "bg-fluent-indigo/20 text-indigo-300"
                      }`}
                    >
                      {item.zone === "consolidated" ? "70% Fluidez" : "30% i+1"}
                    </span>
                  </div>
                  <p className="text-slate-400 leading-relaxed whitespace-pre-line">
                    {item.explanation_es}
                  </p>
                </div>
              ))}
            </div>
          )}

          {block.missions_es.length > 0 && (
            <div className="pt-1 grid gap-1.5">
              {block.missions_es.map((mission, idx) => (
                <div
                  key={mission}
                  className="flex items-center gap-2 text-xs text-slate-300 bg-obsidian-900/70 px-3 py-2 rounded-lg"
                >
                  <CheckCircle2 className="w-3.5 h-3.5 text-fluent-emerald shrink-0" />
                  <span>
                    Misión {idx + 1}: {mission}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  );

  return (
    <div className="min-h-dvh flex flex-col bg-obsidian-900 text-slate-100">
      <header className="sticky top-0 z-30 backdrop-blur-md bg-obsidian-900/90 border-b border-obsidian-800 pt-safe pl-safe pr-safe">
        <div className="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-obsidian-800 border border-obsidian-700 flex items-center justify-center font-bold tracking-tight">
              <span className="text-white">L</span>
              <span className="text-fluent-emerald">F</span>
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-semibold tracking-tight text-white">
                  LEFT Fluent
                </span>
                <span className="text-[11px] font-mono px-2 py-0.5 rounded-full bg-fluent-emerald/15 text-fluent-emerald border border-fluent-emerald/30">
                  {dashboard.skill_vector.cefr_level}
                </span>
              </div>
              <p className="text-[11px] text-slate-400 hidden sm:block">
                Complejidad Oculta · 36 Nodos A1–C2 (0 ms) · Caché TTS SHA-256
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <div className="hidden md:flex items-center bg-obsidian-850 border border-obsidian-700 rounded-xl p-1 text-xs">
              {(
                [
                  { id: "auto", icon: Sparkles, label: "Auto" },
                  { id: "mobile", icon: Smartphone, label: "iPhone" },
                  { id: "tablet", icon: Tablet, label: "Tablet" },
                  { id: "desktop", icon: Monitor, label: "Desktop" },
                ] as const
              ).map(({ id, icon: Icon, label }) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => setLayoutOverride(id)}
                  className={`px-2.5 py-1.5 rounded-lg flex items-center gap-1.5 transition ${
                    layoutOverride === id
                      ? "bg-obsidian-700 text-white font-medium"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  <span>{label}</span>
                </button>
              ))}
            </div>

            <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-obsidian-850 border border-obsidian-700 text-xs">
              <Flame className="w-3.5 h-3.5 text-fluent-amber" />
              <span className="font-semibold">{dashboard.active_streak_days}d</span>
            </div>

            {token ? (
              <button
                type="button"
                onClick={handleLogout}
                className="min-h-[40px] px-3 rounded-xl bg-obsidian-850 hover:bg-obsidian-800 border border-obsidian-700 text-xs flex items-center gap-1.5 text-slate-300"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Salir</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setAuthOpen(true)}
                className="min-h-[40px] px-3.5 rounded-xl bg-fluent-indigo hover:bg-indigo-500 text-white text-xs font-medium flex items-center gap-1.5"
              >
                <LogIn className="w-3.5 h-3.5" />
                <span>Conectar Cuenta</span>
              </button>
            )}
          </div>
        </div>

        {/* Level-2 Engines Navigation Strip */}
        <div className="max-w-7xl mx-auto px-4 pb-2.5 flex items-center gap-2 overflow-x-auto no-scrollbar text-xs">
          <Link
            href="/session"
            className="shrink-0 min-h-[36px] px-3.5 rounded-xl bg-fluent-emerald/15 border border-fluent-emerald/40 text-fluent-emerald font-semibold flex items-center gap-1.5 hover:bg-fluent-emerald/25 transition"
          >
            <Zap className="w-3.5 h-3.5" />
            <span>Ciclo 10m Completo</span>
          </Link>
          <Link
            href="/placement"
            className="shrink-0 min-h-[36px] px-3 rounded-xl bg-obsidian-850 hover:bg-obsidian-800 border border-obsidian-700 text-slate-200 flex items-center gap-1.5 transition"
          >
            <Activity className="w-3.5 h-3.5 text-indigo-300" />
            <span>Diagnóstico CAT (4m)</span>
          </Link>
          <Link
            href="/live"
            className="shrink-0 min-h-[36px] px-3 rounded-xl bg-obsidian-850 hover:bg-obsidian-800 border border-obsidian-700 text-slate-200 flex items-center gap-1.5 transition"
          >
            <Mic className="w-3.5 h-3.5 text-fluent-emerald" />
            <span>Cabina Live (3 Modos)</span>
          </Link>
          <Link
            href="/writing"
            className="shrink-0 min-h-[36px] px-3 rounded-xl bg-obsidian-850 hover:bg-obsidian-800 border border-obsidian-700 text-slate-200 flex items-center gap-1.5 transition"
          >
            <PenTool className="w-3.5 h-3.5 text-indigo-300" />
            <span>Escritura 3 Capas</span>
          </Link>
          <Link
            href="/ultra-bridge"
            className="shrink-0 min-h-[36px] px-3 rounded-xl bg-obsidian-850 hover:bg-obsidian-800 border border-obsidian-700 text-slate-200 flex items-center gap-1.5 transition"
          >
            <Layers className="w-3.5 h-3.5 text-fluent-amber" />
            <span>Puente Gemini Ultra ($0)</span>
          </Link>
        </div>
      </header>

      {statusMessage && (
        <div className="max-w-7xl mx-auto w-full px-4 pt-3">
          <div className="rounded-xl bg-obsidian-850 border border-fluent-emerald/40 px-4 py-2.5 text-xs text-slate-200 flex items-center justify-between">
            <span>{statusMessage}</span>
            <button
              type="button"
              onClick={() => setStatusMessage(null)}
              className="text-slate-400 hover:text-white ml-4"
            >
              ✕
            </button>
          </div>
        </div>
      )}

      {/* 1. MÓVIL / IPHONE VERTICAL */}
      <main className={`${mobileClasses} flex-1 px-4 pt-4 pb-28 space-y-4`}>
        {activeMobileTab === "session" && (
          <>
            <div className="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-4 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-xs text-slate-400">Sesión Elástica Diaria</p>
                  <h2 className="text-lg font-bold text-white">
                    {formatSeconds(plan.total_allocated_seconds)} · Regla 70/30
                  </h2>
                </div>
                <span className="text-xs px-2.5 py-1 rounded-lg bg-fluent-emerald/15 text-fluent-emerald font-mono">
                  0 ms DB
                </span>
              </div>
              {ElasticSelector}
              <button
                type="button"
                onClick={() => void launchInteractivePlayer()}
                className="w-full min-h-[54px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-sm flex items-center justify-center gap-2 shadow-lg shadow-fluent-emerald/20 active:scale-[0.99]"
              >
                <Play className="w-4 h-4 fill-current" />
                <span>Iniciar Reproductor Elástico</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
            {SessionBlocksTimeline}
          </>
        )}

        {activeMobileTab === "catalog" && CurriculumCatalogPicker}

        {activeMobileTab === "vectors" && (
          <div className="space-y-4">
            {SkillVectorsCard}
            <div className="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-4 text-xs space-y-2">
              <p className="font-semibold text-white">Matriz de Triple Dominio FSRS</p>
              <p className="text-slate-400">
                Dominados 3/3: {dashboard.triple_mastery.fully_mastered_count} ·
                Pendientes de voz: {dashboard.triple_mastery.pending_spoken_verification} ·
                Errores activos: {dashboard.pending_errors_count}
              </p>
            </div>
          </div>
        )}

        <nav className="fixed bottom-0 inset-x-0 z-30 bg-obsidian-950/95 backdrop-blur-lg border-t border-obsidian-800 pb-safe pl-safe pr-safe">
          <div className="grid grid-cols-3 gap-1 px-3 pt-2">
            {[
              { id: "session", label: "Sesión Hoy", icon: Zap },
              { id: "catalog", label: "A1–C2", icon: Layers },
              { id: "vectors", label: "Vectores", icon: Activity },
            ].map(({ id, label, icon: Icon }) => {
              const active = activeMobileTab === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() =>
                    setActiveMobileTab(id as "session" | "catalog" | "vectors")
                  }
                  className={`min-h-[50px] rounded-xl flex flex-col items-center justify-center gap-1 text-[11px] font-medium ${
                    active ? "text-fluent-emerald bg-obsidian-850" : "text-slate-400"
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{label}</span>
                </button>
              );
            })}
          </div>
        </nav>
      </main>

      {/* 2. TABLET ANDROID HORIZONTAL (Split-View) */}
      <main
        className={`${tabletClasses} flex-1 w-full max-w-7xl mx-auto px-6 py-6 grid-cols-12 gap-6`}
      >
        <section className="col-span-7 space-y-5">
          <div className="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-4">
            <div className="flex items-center justify-between gap-3">
              <div>
                <p className="text-xs uppercase tracking-wider text-fluent-emerald">
                  Vista Dividida Tablet · Escenario Activo
                </p>
                <h2 className="text-xl font-bold text-white">
                  Arquitectura Elástica ({formatSeconds(plan.total_allocated_seconds)})
                </h2>
              </div>
              <button
                type="button"
                onClick={() => void launchInteractivePlayer()}
                className="min-h-[48px] px-4 rounded-xl bg-fluent-emerald text-obsidian-950 font-semibold text-xs flex items-center gap-2"
              >
                <Play className="w-4 h-4 fill-current" />
                <span>Practicar Ahora</span>
              </button>
            </div>
            {ElasticSelector}
          </div>
          {SessionBlocksTimeline}
        </section>

        <aside className="col-span-5 space-y-5">
          {CurriculumCatalogPicker}
          {SkillVectorsCard}
          <div className="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-2 text-xs">
            <div className="flex items-center gap-2 font-semibold text-white">
              <ShieldCheck className="w-4 h-4 text-fluent-emerald" />
              <span>Estado Audio & Error Ledger</span>
            </div>
            <p className="text-slate-400">
              Audio: <span className="font-mono text-slate-200">{audioState}</span>{" "}
              · Errores pendientes: {dashboard.pending_errors_count}
            </p>
          </div>
        </aside>
      </main>

      {/* 3. PC DESKTOP EJECUTIVO */}
      <main
        className={`${desktopClasses} flex-1 w-full max-w-7xl mx-auto px-6 py-7 grid-cols-12 gap-6`}
      >
        <section className="col-span-4 space-y-5">
          {SkillVectorsCard}
          {CurriculumCatalogPicker}
        </section>

        <section className="col-span-5 space-y-5">
          <div className="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-4">
            <div className="flex items-center justify-between gap-3">
              <div>
                <p className="text-xs uppercase tracking-wider text-fluent-emerald">
                  Orquestador de Sesión Elástica · 0 ms
                </p>
                <h2 className="text-xl font-bold text-white">
                  Plan Activo: {formatSeconds(plan.total_allocated_seconds)} (
                  {Math.round(plan.cognitive_mix.consolidated_ratio * 100)}% /{" "}
                  {Math.round(plan.cognitive_mix.friction_i_plus_1_ratio * 100)}%)
                </h2>
              </div>
              <button
                type="button"
                onClick={() => void launchInteractivePlayer()}
                className="min-h-[48px] px-5 rounded-xl bg-fluent-emerald text-obsidian-950 font-bold text-xs flex items-center gap-2 hover:brightness-110 transition shadow-lg shadow-fluent-emerald/20"
              >
                <Play className="w-4 h-4 fill-current" />
                <span>Iniciar Sesión</span>
              </button>
            </div>
            {ElasticSelector}
          </div>

          {SessionBlocksTimeline}
        </section>

        <aside className="col-span-3 space-y-5">
          <div className="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-3">
            <h3 className="text-sm font-semibold text-white">
              Matriz FSRS de Triple Dominio
            </h3>
            <div className="grid grid-cols-3 gap-2 text-center text-xs">
              <div className="rounded-xl bg-obsidian-900 p-3 border border-obsidian-800">
                <p className="text-slate-400">Vencidos</p>
                <p className="text-lg font-bold text-white mt-0.5">
                  {dashboard.triple_mastery.due_now_count}
                </p>
              </div>
              <div className="rounded-xl bg-obsidian-900 p-3 border border-obsidian-800">
                <p className="text-slate-400">Escritos</p>
                <p className="text-lg font-bold text-indigo-300 mt-0.5">
                  {dashboard.triple_mastery.total_items -
                    dashboard.triple_mastery.pending_written_verification}
                </p>
              </div>
              <div className="rounded-xl bg-obsidian-900 p-3 border border-obsidian-800">
                <p className="text-slate-400">Maestría 3/3</p>
                <p className="text-lg font-bold text-fluent-emerald mt-0.5">
                  {dashboard.triple_mastery.fully_mastered_count}
                </p>
              </div>
            </div>
          </div>

          <div className="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-3">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <Keyboard className="w-4 h-4 text-indigo-300" />
              <span>Atajos Ejecutivos PC</span>
            </h3>
            <ul className="space-y-2 text-xs text-slate-300">
              <li className="flex justify-between">
                <span>Modo 5m / 10m / 20m+ / 1m</span>
                <kbd className="font-mono px-1.5 py-0.5 rounded bg-obsidian-900 border border-obsidian-700">
                  1 · 2 · 3 · 4
                </kbd>
              </li>
              <li className="flex justify-between">
                <span>Lanzar Reproductor</span>
                <kbd className="font-mono px-1.5 py-0.5 rounded bg-obsidian-900 border border-obsidian-700">
                  Espacio
                </kbd>
              </li>
              <li className="flex justify-between">
                <span>En Práctica: Validar / Audio</span>
                <kbd className="font-mono px-1.5 py-0.5 rounded bg-obsidian-900 border border-obsidian-700">
                  Enter · R
                </kbd>
              </li>
            </ul>
          </div>

          <div className="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-2">
            <h3 className="text-sm font-semibold text-white">
              Error Ledger Activo
            </h3>
            <p className="text-xs text-slate-400 leading-relaxed">
              <strong className="text-fluent-amber">
                {dashboard.pending_errors_count} errores pendientes
              </strong>{" "}
              programados para rescate prioritario en tus primeros 2 minutos.
            </p>
          </div>
        </aside>
      </main>

      {authOpen && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <form
            onSubmit={(e) => void handleAuthSubmit(e)}
            className="w-full max-w-md rounded-2xl bg-obsidian-850 border border-obsidian-700 p-6 space-y-4"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold text-white">
                {authMode === "register"
                  ? "Crear Cuenta LEFT Fluent"
                  : "Iniciar Sesión"}
              </h3>
              <button
                type="button"
                onClick={() => setAuthOpen(false)}
                className="text-slate-400 hover:text-white"
              >
                ✕
              </button>
            </div>

            {authMode === "register" && (
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  Nombre para mostrar
                </label>
                <input
                  type="text"
                  required
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Elena Rojas"
                  className="w-full min-h-[46px] px-3.5 rounded-xl bg-obsidian-900 border border-obsidian-700 text-base text-white focus:outline-none focus:border-fluent-emerald"
                />
              </div>
            )}

            <div>
              <label className="block text-xs text-slate-400 mb-1">
                Correo corporativo o personal
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="elena@left.corp"
                className="w-full min-h-[46px] px-3.5 rounded-xl bg-obsidian-900 border border-obsidian-700 text-base text-white focus:outline-none focus:border-fluent-emerald"
              />
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">
                Contraseña (mín. 8 caracteres)
              </label>
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full min-h-[46px] px-3.5 rounded-xl bg-obsidian-900 border border-obsidian-700 text-base text-white focus:outline-none focus:border-fluent-emerald"
              />
            </div>

            <button
              type="submit"
              disabled={isLoading}
              className="w-full min-h-[48px] rounded-xl bg-fluent-emerald text-obsidian-950 font-semibold text-sm disabled:opacity-50"
            >
              {isLoading
                ? "Conectando con Cloud Backend..."
                : authMode === "register"
                  ? "Registrar e Inicializar Vectores"
                  : "Entrar"}
            </button>

            <button
              type="button"
              onClick={() =>
                setAuthMode(authMode === "register" ? "login" : "register")
              }
              className="w-full text-xs text-slate-400 hover:text-white pt-1"
            >
              {authMode === "register"
                ? "¿Ya tienes cuenta? Inicia sesión"
                : "¿Primera vez? Crear cuenta nueva"}
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
