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
  Layers,
  LogOut,
  Mic,
  PenTool,
  Play,
  Sparkles,
  Zap,
} from "lucide-react";
import ElasticSessionPlayer from "@/components/player/ElasticSessionPlayer";
import {
  AUTH_CHANGE_EVENT,
  buildPreviewDashboard,
  buildPreviewPracticeNode,
  buildPreviewSessionPlan,
  fetchDashboard,
  fetchNodeSummaries,
  fetchPracticeNode,
  getStoredToken,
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

const LEVEL_INFO: ReadonlyArray<{
  band: CEFRLevel;
  shortLabel: string;
  fullLabel: string;
}> = [
  { band: "A1", shortLabel: "A1 · Desde Cero", fullLabel: "Nivel Inicial A1 (Desde Cero)" },
  { band: "A2", shortLabel: "A2 · Básico", fullLabel: "Nivel Básico A2" },
  { band: "B1", shortLabel: "B1 · Intermedio", fullLabel: "Nivel Intermedio B1" },
  { band: "B2", shortLabel: "B2 · Fluido", fullLabel: "Nivel Intermedio Alto B2" },
  { band: "C1", shortLabel: "C1 · Avanzado", fullLabel: "Nivel Avanzado C1" },
  { band: "C2", shortLabel: "C2 · Experto", fullLabel: "Nivel Experto C2" },
];

const SKILL_LABELS: ReadonlyArray<{
  key: "listening" | "speaking" | "writing" | "grammar" | "lexical_range";
  label: string;
}> = [
  { key: "speaking", label: "Hablar" },
  { key: "listening", label: "Entender al escuchar" },
  { key: "writing", label: "Escribir" },
  { key: "lexical_range", label: "Vocabulario" },
  { key: "grammar", label: "Gramática" },
];

const SKILL_FOCUS_ES: Record<string, string> = {
  speaking: "Hablar",
  listening: "Escuchar",
  writing: "Escribir",
  grammar: "Gramática",
  lexical_range: "Vocabulario",
  vocabulary: "Vocabulario",
};

function getFriendlyLevelName(level: CEFRLevel): string {
  return (
    LEVEL_INFO.find((item) => item.band === level)?.fullLabel ?? `Nivel ${level}`
  );
}

export default function LeftFluentWorkspace() {
  const [token, setToken] = useState<string | null>(null);
  const [dashboard, setDashboard] = useState<DashboardResponse>(() => ({
    ...buildPreviewDashboard(),
    skill_vector: {
      ...buildPreviewDashboard().skill_vector,
      cefr_level: "A1",
      listening: 0,
      speaking: 0,
      writing: 0,
      grammar: 0,
      lexical_range: 0,
    },
  }));
  const [plan, setPlan] = useState<SessionPlanResponse>(() =>
    buildPreviewSessionPlan(10),
  );
  const [selectedMinutes, setSelectedMinutes] = useState<number>(10);
  const [activeMobileTab, setActiveMobileTab] = useState<
    "session" | "catalog" | "vectors"
  >("session");

  const [catalogNodes, setCatalogNodes] = useState<NodeSummary[]>([]);
  const [selectedCefrFilter, setSelectedCefrFilter] = useState<CEFRLevel>("A1");
  const [activePlayerNode, setActivePlayerNode] =
    useState<CurriculumNode | null>(null);
  const [loadingLesson, setLoadingLesson] = useState<boolean>(false);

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

  const refreshAllUserData = useCallback(async () => {
    const existing = getStoredToken();
    setToken(existing);
    try {
      const nodes = await fetchNodeSummaries();
      setCatalogNodes(nodes);
    } catch {
      setCatalogNodes([]);
    }

    if (!existing) {
      return;
    }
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
  }, []);

  useEffect(() => {
    void refreshAllUserData();
    const onAuthChange = () => {
      void refreshAllUserData();
    };
    window.addEventListener(AUTH_CHANGE_EVENT, onAuthChange);
    return () => window.removeEventListener(AUTH_CHANGE_EVENT, onAuthChange);
  }, [refreshAllUserData]);

  const launchInteractivePlayer = useCallback(
    async (slugOverride?: string) => {
      setLoadingLesson(true);
      await unlockIosAudioContext();

      const firstMatchingLevelNode = catalogNodes.find(
        (n) => n.cefr_level === dashboard.skill_vector.cefr_level,
      )?.node_slug;

      const candidateSlug =
        slugOverride ??
        plan.blocks.find((b) => Boolean(b.node_slug))?.node_slug ??
        firstMatchingLevelNode ??
        "a1-travel-airport-boarding-01";

      try {
        const detail = await fetchPracticeNode(candidateSlug);
        setActivePlayerNode(detail.node);
      } catch {
        setActivePlayerNode(buildPreviewPracticeNode());
      } finally {
        setLoadingLesson(false);
      }
    },
    [catalogNodes, dashboard.skill_vector.cefr_level, plan.blocks],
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
            // Keep current vector
          }
        })();
      }
    },
    [token],
  );

  // Desktop subtle keyboard shortcuts (`1-4` duration, `Space` start)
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
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activePlayerNode, launchInteractivePlayer, loadPlan, token]);

  const handleLogout = () => {
    setStoredToken(null);
    setToken(null);
  };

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

  const filteredCatalog = catalogNodes.filter(
    (n) => n.cefr_level === selectedCefrFilter,
  );

  const isBrandNewUser =
    dashboard.needs_placement_test && dashboard.triple_mastery.total_items === 0;

  const DurationSelector = (
    <div className="space-y-2">
      <p className="text-xs font-medium text-slate-300">
        ¿Cuánto tiempo quieres practicar hoy?
      </p>
      <div className="flex flex-wrap items-center gap-2">
        {[
          { mins: 5, label: "5 min (Rápida)" },
          { mins: 10, label: "10 min (Ideal)" },
          { mins: 20, label: "20 min (Completa)" },
          { mins: 1, label: "Solo 1 min" },
        ].map((opt) => {
          const active = selectedMinutes === opt.mins;
          return (
            <button
              key={opt.mins}
              type="button"
              onClick={() => void loadPlan(opt.mins, token)}
              className={`min-h-[44px] px-3.5 rounded-xl text-xs sm:text-sm font-medium transition-all flex items-center gap-1.5 ${
                active
                  ? "bg-fluent-emerald text-obsidian-950 font-bold shadow-lg shadow-fluent-emerald/20"
                  : "bg-obsidian-900 text-slate-300 hover:bg-obsidian-800 border border-obsidian-700"
              }`}
            >
              <Clock className="w-3.5 h-3.5" />
              <span>{opt.label}</span>
            </button>
          );
        })}
      </div>
    </div>
  );

  const WelcomeGuideCard = isBrandNewUser ? (
    <div className="rounded-2xl bg-gradient-to-br from-fluent-indigo/20 via-obsidian-850 to-fluent-emerald/10 border border-fluent-emerald/40 p-5 space-y-3">
      <div className="flex items-center gap-2 text-fluent-emerald text-xs font-semibold uppercase tracking-wide">
        <Sparkles className="w-4 h-4" />
        <span>Guía Rápida para Empezar</span>
      </div>
      <h2 className="text-lg sm:text-xl font-bold text-white">
        ¡Hola, {dashboard.user.display_name}! ¿Por dónde empezamos?
      </h2>
      <p className="text-sm text-slate-200 leading-relaxed">
        Si quieres empezar <strong>desde cero paso a paso</strong>, toca el botón verde{" "}
        <strong>«Empezar mi Lección de Hoy»</strong>. Si ya sabes algo de inglés y quieres que ajustemos tu nivel, haz primero la prueba corta de 4 minutos:
      </p>
      <div className="flex flex-wrap gap-2.5 pt-1">
        <button
          type="button"
          onClick={() => void launchInteractivePlayer("a1-travel-airport-boarding-01")}
          className="min-h-[46px] px-4 rounded-xl bg-fluent-emerald text-obsidian-950 font-bold text-xs sm:text-sm flex items-center gap-2 shadow-lg shadow-fluent-emerald/20"
        >
          <Play className="w-4 h-4 fill-current" />
          <span>Empezar desde Cero (Lección 1)</span>
        </button>
        <Link
          href="/placement"
          className="min-h-[46px] px-4 rounded-xl bg-obsidian-900 hover:bg-obsidian-800 border border-obsidian-700 text-white font-semibold text-xs sm:text-sm flex items-center gap-2"
        >
          <Activity className="w-4 h-4 text-indigo-300" />
          <span>Saber mi nivel actual (4 min)</span>
        </Link>
      </div>
    </div>
  ) : null;

  const MainDailyLessonCard = (
    <div className="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-5 sm:p-6 space-y-5">
      <div className="space-y-1">
        <span className="inline-block text-xs font-semibold text-fluent-emerald">
          Paso 1 · Tu práctica recomendada
        </span>
        <h2 className="text-xl sm:text-2xl font-bold text-white">
          Tu Lección Guiada de Hoy
        </h2>
        <p className="text-sm text-slate-300 leading-relaxed">
          Escucharás cómo se pronuncia cada frase en inglés, verás su explicación sencilla en español y responderás ejercicios cortos sin prisa.
        </p>
      </div>

      {DurationSelector}

      <button
        type="button"
        disabled={loadingLesson}
        onClick={() => void launchInteractivePlayer()}
        className="w-full min-h-[56px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-base flex items-center justify-center gap-2.5 shadow-lg shadow-fluent-emerald/25 hover:brightness-110 active:scale-[0.99] transition disabled:opacity-60"
      >
        <Play className="w-5 h-5 fill-current" />
        <span>
          {loadingLesson ? "Abriendo tu lección..." : "Empezar mi Lección de Hoy"}
        </span>
        <ArrowRight className="w-5 h-5" />
      </button>
    </div>
  );

  const PracticeToolsGrid = (
    <div className="space-y-3">
      <h3 className="text-sm font-semibold text-slate-200 px-1">
        Otras formas de practicar cuando quieras
      </h3>
      <div className="grid sm:grid-cols-2 gap-3">
        <Link
          href="/live"
          className="rounded-2xl bg-obsidian-850 hover:bg-obsidian-800 border border-obsidian-700 p-4 flex items-start gap-3.5 transition group"
        >
          <div className="w-11 h-11 rounded-xl bg-fluent-emerald/15 border border-fluent-emerald/30 flex items-center justify-center shrink-0">
            <Mic className="w-5 h-5 text-fluent-emerald" />
          </div>
          <div className="space-y-1">
            <p className="text-sm font-bold text-white group-hover:text-fluent-emerald transition">
              Hablar con Profesor de Voz
            </p>
            <p className="text-xs text-slate-300 leading-relaxed">
              Conversa por micrófono en inglés como en una llamada real, con ayuda en pantalla.
            </p>
          </div>
        </Link>

        <Link
          href="/writing"
          className="rounded-2xl bg-obsidian-850 hover:bg-obsidian-800 border border-obsidian-700 p-4 flex items-start gap-3.5 transition group"
        >
          <div className="w-11 h-11 rounded-xl bg-fluent-indigo/20 border border-fluent-indigo/40 flex items-center justify-center shrink-0">
            <PenTool className="w-5 h-5 text-indigo-300" />
          </div>
          <div className="space-y-1">
            <p className="text-sm font-bold text-white group-hover:text-indigo-300 transition">
              Corregir lo que Escribo
            </p>
            <p className="text-xs text-slate-300 leading-relaxed">
              Escribe un mensaje o correo y recibe al instante cómo lo diría un hablante nativo.
            </p>
          </div>
        </Link>

        <Link
          href="/session"
          className="rounded-2xl bg-obsidian-850 hover:bg-obsidian-800 border border-obsidian-700 p-4 flex items-start gap-3.5 transition group"
        >
          <div className="w-11 h-11 rounded-xl bg-fluent-amber/15 border border-fluent-amber/30 flex items-center justify-center shrink-0">
            <Zap className="w-5 h-5 text-fluent-amber" />
          </div>
          <div className="space-y-1">
            <p className="text-sm font-bold text-white group-hover:text-fluent-amber transition">
              Rutina Completa (10 min)
            </p>
            <p className="text-xs text-slate-300 leading-relaxed">
              Una clase guiada que une repaso, lección nueva, voz y escritura en 4 pasos.
            </p>
          </div>
        </Link>

        <Link
          href="/placement"
          className="rounded-2xl bg-obsidian-850 hover:bg-obsidian-800 border border-obsidian-700 p-4 flex items-start gap-3.5 transition group"
        >
          <div className="w-11 h-11 rounded-xl bg-obsidian-800 border border-obsidian-700 flex items-center justify-center shrink-0">
            <Activity className="w-5 h-5 text-slate-200" />
          </div>
          <div className="space-y-1">
            <p className="text-sm font-bold text-white group-hover:text-fluent-emerald transition">
              Medir mi Nivel Actual
            </p>
            <p className="text-xs text-slate-300 leading-relaxed">
              Haz un test corto de 4 minutos para ajustar la dificultad de tus clases.
            </p>
          </div>
        </Link>
      </div>
    </div>
  );

  const CurriculumCatalogPicker = (
    <div className="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-4">
      <div className="space-y-1">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <BookOpen className="w-4 h-4 text-fluent-emerald" />
            <h3 className="text-base font-bold text-white">
              Elegir Lección por Nivel
            </h3>
          </div>
          <span className="text-xs text-slate-400">
            {catalogNodes.length > 0 ? `${catalogNodes.length} lecciones` : "36 lecciones"}
          </span>
        </div>
        <p className="text-xs text-slate-300">
          Toca un nivel y elige cualquier tema que te interese practicar hoy:
        </p>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {LEVEL_INFO.map(({ band, shortLabel }) => (
          <button
            key={band}
            type="button"
            onClick={() => setSelectedCefrFilter(band)}
            className={`px-3 py-2 rounded-xl text-xs font-semibold transition ${
              selectedCefrFilter === band
                ? "bg-fluent-indigo text-white shadow"
                : "bg-obsidian-900 text-slate-300 hover:text-white border border-obsidian-800"
            }`}
          >
            {shortLabel}
          </button>
        ))}
      </div>

      {filteredCatalog.length > 0 ? (
        <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
          {filteredCatalog.map((n, index) => (
            <button
              key={n.node_slug}
              type="button"
              onClick={() => void launchInteractivePlayer(n.node_slug)}
              className="w-full text-left rounded-xl bg-obsidian-900 hover:bg-obsidian-800 border border-obsidian-800 p-3.5 transition flex items-center justify-between gap-3"
            >
              <div className="space-y-0.5">
                <p className="text-sm font-semibold text-white">
                  Lección {index + 1}: {n.title}
                </p>
                <p className="text-xs text-slate-400">
                  Enfoque: {SKILL_FOCUS_ES[n.skill_focus] ?? n.skill_focus} ·{" "}
                  {n.exercise_count} ejercicios cortos
                </p>
              </div>
              <span className="shrink-0 px-3 py-1.5 rounded-lg bg-fluent-emerald/15 text-fluent-emerald text-xs font-semibold flex items-center gap-1">
                <Play className="w-3.5 h-3.5 fill-current" />
                <span>Abrir</span>
              </span>
            </button>
          ))}
        </div>
      ) : (
        <button
          type="button"
          onClick={() => void launchInteractivePlayer("a1-travel-airport-boarding-01")}
          className="w-full text-left rounded-xl bg-obsidian-900 hover:bg-obsidian-800 border border-obsidian-800 p-4 transition flex items-center justify-between gap-3"
        >
          <div>
            <p className="text-sm font-semibold text-white">
              Lección 1: Aeropuerto, control migratorio y puerta de embarque
            </p>
            <p className="text-xs text-slate-400">
              Nivel Inicial A1 · Frases esenciales con audio
            </p>
          </div>
          <Play className="w-4 h-4 text-fluent-emerald shrink-0" />
        </button>
      )}
    </div>
  );

  const ProgressCard = (
    <div className="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-4">
      <div>
        <p className="text-xs text-fluent-emerald font-semibold">Tu Progreso</p>
        <h3 className="text-lg font-bold text-white">
          {getFriendlyLevelName(dashboard.skill_vector.cefr_level)}
        </h3>
      </div>

      <div className="grid grid-cols-3 gap-2 text-center text-xs">
        <div className="rounded-xl bg-obsidian-900 p-3 border border-obsidian-800">
          <p className="text-lg font-bold text-fluent-emerald">
            {dashboard.triple_mastery.fully_mastered_count}
          </p>
          <p className="text-[11px] text-slate-300 mt-0.5">Frases dominadas</p>
        </div>
        <div className="rounded-xl bg-obsidian-900 p-3 border border-obsidian-800">
          <p className="text-lg font-bold text-indigo-300">
            {dashboard.triple_mastery.total_items}
          </p>
          <p className="text-[11px] text-slate-300 mt-0.5">Practicadas</p>
        </div>
        <div className="rounded-xl bg-obsidian-900 p-3 border border-obsidian-800">
          <p className="text-lg font-bold text-fluent-amber">
            {dashboard.pending_errors_count}
          </p>
          <p className="text-[11px] text-slate-300 mt-0.5">Por reforzar</p>
        </div>
      </div>

      <div className="space-y-3 pt-1">
        {SKILL_LABELS.map(({ key, label }) => {
          const val = dashboard.skill_vector[key];
          const pct = Math.min(100, Math.round(val / 10));
          return (
            <div key={key} className="space-y-1">
              <div className="flex justify-between text-xs">
                <span className="text-slate-200">{label}</span>
                <span className="font-semibold text-slate-300">{pct}%</span>
              </div>
              <div className="h-2 rounded-full bg-obsidian-950 overflow-hidden">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-fluent-indigo to-fluent-emerald transition-all duration-300"
                  style={{ width: `${Math.max(4, pct)}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );

  const TodayStepsPreview = (
    <div className="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-3">
      <h3 className="text-sm font-bold text-white">
        ¿Qué veremos en tu sesión de hoy?
      </h3>
      <div className="space-y-2.5">
        {plan.blocks.map((block) => (
          <div
            key={block.block_order}
            className="rounded-xl bg-obsidian-900 border border-obsidian-800 p-3.5 flex items-start gap-3"
          >
            <CheckCircle2 className="w-4 h-4 text-fluent-emerald shrink-0 mt-0.5" />
            <div className="space-y-1 flex-1">
              <p className="text-xs sm:text-sm font-semibold text-white">
                {block.title_es}
              </p>
              {block.items[0] && (
                <p className="text-xs text-slate-300">
                  Ejemplo: <span className="text-fluent-emerald">“{block.items[0].prompt_en}”</span>
                </p>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );

  return (
    <div className="min-h-dvh flex flex-col bg-obsidian-900 text-slate-100">
      <header className="sticky top-0 z-30 backdrop-blur-md bg-obsidian-900/90 border-b border-obsidian-800 pt-safe pl-safe pr-safe">
        <div className="max-w-6xl mx-auto px-4 py-3 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-obsidian-800 border border-obsidian-700 flex items-center justify-center font-bold tracking-tight">
              <span className="text-white">L</span>
              <span className="text-fluent-emerald">F</span>
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-bold tracking-tight text-white">
                  LEFT Fluent
                </span>
                <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-fluent-emerald/15 text-fluent-emerald border border-fluent-emerald/30">
                  Nivel {dashboard.skill_vector.cefr_level}
                </span>
              </div>
              <p className="text-xs text-slate-300">
                Hola, {dashboard.user.display_name}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <div
              title="Días practicando"
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-obsidian-850 border border-obsidian-700 text-xs"
            >
              <Flame className="w-4 h-4 text-fluent-amber" />
              <span className="font-semibold">
                {dashboard.active_streak_days} {dashboard.active_streak_days === 1 ? "día" : "días"}
              </span>
            </div>

            <button
              type="button"
              onClick={handleLogout}
              className="min-h-[40px] px-3.5 rounded-xl bg-obsidian-850 hover:bg-obsidian-800 border border-obsidian-700 text-xs font-medium flex items-center gap-1.5 text-slate-200"
            >
              <LogOut className="w-4 h-4" />
              <span>Salir</span>
            </button>
          </div>
        </div>
      </header>

      {/* 1. MÓVIL / IPHONE VERTICAL */}
      <main className="block md:hidden flex-1 px-4 pt-4 pb-28 space-y-4">
        {activeMobileTab === "session" && (
          <>
            {WelcomeGuideCard}
            {MainDailyLessonCard}
            {PracticeToolsGrid}
            {TodayStepsPreview}
          </>
        )}

        {activeMobileTab === "catalog" && CurriculumCatalogPicker}

        {activeMobileTab === "vectors" && ProgressCard}

        <nav className="fixed bottom-0 inset-x-0 z-30 bg-obsidian-950/95 backdrop-blur-lg border-t border-obsidian-800 pb-safe pl-safe pr-safe">
          <div className="grid grid-cols-3 gap-1 px-3 pt-2 pb-1">
            {[
              { id: "session", label: "Inicio", icon: Zap },
              { id: "catalog", label: "Lecciones", icon: Layers },
              { id: "vectors", label: "Mi Avance", icon: Activity },
            ].map(({ id, label, icon: Icon }) => {
              const active = activeMobileTab === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() =>
                    setActiveMobileTab(id as "session" | "catalog" | "vectors")
                  }
                  className={`min-h-[50px] rounded-xl flex flex-col items-center justify-center gap-1 text-xs font-semibold ${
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

      {/* 2. TABLET Y PC DESKTOP (Limpio en 2 columnas claras) */}
      <main className="hidden md:grid flex-1 w-full max-w-6xl mx-auto px-6 py-7 grid-cols-12 gap-6">
        <section className="col-span-7 space-y-5">
          {WelcomeGuideCard}
          {MainDailyLessonCard}
          {PracticeToolsGrid}
          {TodayStepsPreview}
        </section>

        <aside className="col-span-5 space-y-5">
          {ProgressCard}
          {CurriculumCatalogPicker}
        </aside>
      </main>
    </div>
  );
}
