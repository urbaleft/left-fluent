"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  BookOpen,
  ChevronDown,
  ChevronUp,
  LogOut,
  Mic,
  PenTool,
  Play,
  Volume2,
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
  label: string;
}> = [
  { band: "A1", label: "Nivel 1 · Desde Cero" },
  { band: "A2", label: "Nivel 2 · Básico" },
  { band: "B1", label: "Nivel 3 · Intermedio" },
  { band: "B2", label: "Nivel 4 · Conversacional" },
  { band: "C1", label: "Nivel 5 · Avanzado" },
  { band: "C2", label: "Nivel 6 · Experto" },
];

export default function LeftFluentWorkspace() {
  const [token, setToken] = useState<string | null>(null);
  const [dashboard, setDashboard] = useState<DashboardResponse>(() => ({
    ...buildPreviewDashboard(),
    skill_vector: {
      ...buildPreviewDashboard().skill_vector,
      cefr_level: "A1",
    },
  }));
  const [plan, setPlan] = useState<SessionPlanResponse>(() =>
    buildPreviewSessionPlan(5),
  );
  const [catalogNodes, setCatalogNodes] = useState<NodeSummary[]>([]);
  const [selectedCefrFilter, setSelectedCefrFilter] = useState<CEFRLevel>("A1");
  const [activePlayerNode, setActivePlayerNode] =
    useState<CurriculumNode | null>(null);
  const [loadingLesson, setLoadingLesson] = useState<boolean>(false);
  const [showMoreOptions, setShowMoreOptions] = useState<boolean>(false);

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
        requestSessionPlan(5, existing),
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
        (n) => n.cefr_level === selectedCefrFilter,
      )?.node_slug;

      const candidateSlug =
        slugOverride ??
        firstMatchingLevelNode ??
        plan.blocks.find((b) => Boolean(b.node_slug))?.node_slug ??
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
    [catalogNodes, plan.blocks, selectedCefrFilter],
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

  const handleLogout = () => {
    setStoredToken(null);
    setToken(null);
  };

  if (activePlayerNode) {
    return (
      <ElasticSessionPlayer
        node={activePlayerNode}
        initialMode="express_5m"
        token={token}
        onExit={handlePlayerExit}
      />
    );
  }

  const filteredCatalog = catalogNodes.filter(
    (n) => n.cefr_level === selectedCefrFilter,
  );

  return (
    <div className="min-h-dvh flex flex-col bg-obsidian-900 text-slate-100">
      <header className="sticky top-0 z-30 backdrop-blur-md bg-obsidian-900/95 border-b border-obsidian-800 pt-safe pl-safe pr-safe">
        <div className="max-w-2xl mx-auto px-4 py-3.5 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-obsidian-800 border border-obsidian-700 flex items-center justify-center font-bold">
              <span className="text-white">L</span>
              <span className="text-fluent-emerald">F</span>
            </div>
            <span className="font-bold text-base text-white">LEFT Fluent</span>
          </div>

          <button
            type="button"
            onClick={handleLogout}
            className="min-h-[40px] px-3.5 rounded-xl bg-obsidian-850 hover:bg-obsidian-800 border border-obsidian-700 text-xs font-medium flex items-center gap-1.5 text-slate-300"
          >
            <LogOut className="w-4 h-4" />
            <span>Salir</span>
          </button>
        </div>
      </header>

      <main className="flex-1 w-full max-w-2xl mx-auto px-4 py-8 pb-16 space-y-6">
        <div className="text-center space-y-2">
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white">
            ¡Hola! ¿Qué quieres hacer hoy?
          </h1>
          <p className="text-sm sm:text-base text-slate-300">
            Toca cualquiera de estos 3 botones para empezar:
          </p>
        </div>

        {/* LAS 3 ÚNICAS OPCIONES PRINCIPALES — GRANDES, CLARAS E IMPOSIBLES DE PERDERSE */}
        <div className="space-y-4">
          {/* BOTÓN 1: APRENDER FRASES PASO A PASO */}
          <button
            type="button"
            disabled={loadingLesson}
            onClick={() => void launchInteractivePlayer()}
            className="w-full text-left rounded-3xl bg-fluent-emerald text-obsidian-950 p-6 shadow-xl shadow-fluent-emerald/20 hover:brightness-105 active:scale-[0.99] transition flex items-center justify-between gap-4 disabled:opacity-60"
          >
            <div className="flex items-center gap-4">
              <div className="w-14 h-14 rounded-2xl bg-black/15 flex items-center justify-center shrink-0">
                <Volume2 className="w-7 h-7 text-obsidian-950" />
              </div>
              <div className="space-y-1">
                <p className="text-lg sm:text-xl font-extrabold leading-tight">
                  {loadingLesson
                    ? "Abriendo lección..."
                    : "1. Aprender Frases con Audio"}
                </p>
                <p className="text-xs sm:text-sm font-medium text-obsidian-950/80 leading-snug">
                  Primero escuchas qué significa en español y luego respondes preguntas fáciles.
                </p>
              </div>
            </div>
            <ArrowRight className="w-6 h-6 shrink-0" />
          </button>

          {/* BOTÓN 2: HABLAR POR VOZ */}
          <Link
            href="/live"
            className="w-full rounded-3xl bg-obsidian-850 hover:bg-obsidian-800 border-2 border-obsidian-700 hover:border-fluent-emerald/50 p-6 transition flex items-center justify-between gap-4"
          >
            <div className="flex items-center gap-4">
              <div className="w-14 h-14 rounded-2xl bg-fluent-indigo/20 border border-fluent-indigo/40 flex items-center justify-center shrink-0">
                <Mic className="w-7 h-7 text-indigo-300" />
              </div>
              <div className="space-y-1">
                <p className="text-lg sm:text-xl font-bold text-white leading-tight">
                  2. Hablar por Micrófono
                </p>
                <p className="text-xs sm:text-sm text-slate-300 leading-snug">
                  Conversa en voz alta con tu profesor virtual como en una llamada.
                </p>
              </div>
            </div>
            <ArrowRight className="w-6 h-6 text-slate-400 shrink-0" />
          </Link>

          {/* BOTÓN 3: ESCRIBIR / TRADUCIR */}
          <Link
            href="/writing"
            className="w-full rounded-3xl bg-obsidian-850 hover:bg-obsidian-800 border-2 border-obsidian-700 hover:border-indigo-400/50 p-6 transition flex items-center justify-between gap-4"
          >
            <div className="flex items-center gap-4">
              <div className="w-14 h-14 rounded-2xl bg-fluent-amber/15 border border-fluent-amber/40 flex items-center justify-center shrink-0">
                <PenTool className="w-7 h-7 text-fluent-amber" />
              </div>
              <div className="space-y-1">
                <p className="text-lg sm:text-xl font-bold text-white leading-tight">
                  3. Escribir y Corregir una Frase
                </p>
                <p className="text-xs sm:text-sm text-slate-300 leading-snug">
                  Escribe un mensaje o idea y mira cómo se dice bien en inglés.
                </p>
              </div>
            </div>
            <ArrowRight className="w-6 h-6 text-slate-400 shrink-0" />
          </Link>
        </div>

        {/* SECCIÓN OPCIONAL PLEGADA PARA CERO RUIDO VISUAL */}
        <div className="pt-2">
          <button
            type="button"
            onClick={() => setShowMoreOptions((v) => !v)}
            className="w-full min-h-[48px] rounded-2xl bg-obsidian-850/70 hover:bg-obsidian-850 border border-obsidian-800 px-4 text-xs sm:text-sm font-semibold text-slate-300 flex items-center justify-center gap-2 transition"
          >
            <BookOpen className="w-4 h-4 text-fluent-emerald" />
            <span>
              {showMoreOptions
                ? "Ocultar lista de lecciones y niveles"
                : "Elegir otra lección o cambiar de nivel"}
            </span>
            {showMoreOptions ? (
              <ChevronUp className="w-4 h-4" />
            ) : (
              <ChevronDown className="w-4 h-4" />
            )}
          </button>

          {showMoreOptions && (
            <div className="mt-4 rounded-3xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-5">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <p className="text-sm font-bold text-white">
                  Selecciona tu nivel:
                </p>
                <Link
                  href="/placement"
                  className="text-xs font-semibold text-fluent-emerald hover:underline flex items-center gap-1"
                >
                  <Activity className="w-3.5 h-3.5" />
                  <span>¿No sabes tu nivel? Hacer test rápido</span>
                </Link>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                {LEVEL_INFO.map(({ band, label }) => (
                  <button
                    key={band}
                    type="button"
                    onClick={() => setSelectedCefrFilter(band)}
                    className={`min-h-[44px] px-3 rounded-xl text-xs font-semibold transition ${
                      selectedCefrFilter === band
                        ? "bg-fluent-indigo text-white shadow"
                        : "bg-obsidian-900 text-slate-300 hover:text-white border border-obsidian-800"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>

              <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                {filteredCatalog.map((n, index) => (
                  <button
                    key={n.node_slug}
                    type="button"
                    onClick={() => void launchInteractivePlayer(n.node_slug)}
                    className="w-full text-left rounded-2xl bg-obsidian-900 hover:bg-obsidian-800 border border-obsidian-800 p-3.5 transition flex items-center justify-between gap-3"
                  >
                    <div>
                      <p className="text-sm font-semibold text-white">
                        Lección {index + 1}: {n.title}
                      </p>
                      <p className="text-xs text-slate-400">
                        {n.exercise_count} ejercicios cortos con audio
                      </p>
                    </div>
                    <Play className="w-4 h-4 text-fluent-emerald fill-current shrink-0" />
                  </button>
                ))}
              </div>

              <div className="pt-2 border-t border-obsidian-800 flex justify-between text-xs text-slate-400">
                <span>
                  Frases dominadas:{" "}
                  <strong className="text-fluent-emerald">
                    {dashboard.triple_mastery.fully_mastered_count}
                  </strong>
                </span>
                <span>
                  Días practicando:{" "}
                  <strong className="text-white">
                    {dashboard.active_streak_days}
                  </strong>
                </span>
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
