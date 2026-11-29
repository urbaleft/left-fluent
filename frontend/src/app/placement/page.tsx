"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Mic,
  Sparkles,
  Volume2,
  Zap,
} from "lucide-react";
import SkillRadarChart from "@/components/SkillRadarChart";
import { getStoredToken, playTtsAudio } from "@/lib/api/client";
import {
  finalizeCatPlacement,
  startCatPlacement,
  submitCatStep,
} from "@/lib/api/phase3";
import type {
  CATFinalizeResponse,
  CATItem,
  CATTraceEntry,
} from "@/types/api";

const OFFLINE_CAT_ITEMS: CATItem[] = [
  {
    item_id: "b1_n1_ex1",
    node_slug: "b1-lexical-work-phrasal-verbs-01",
    cefr_level: "B1",
    skill_axis: "lexical_range",
    difficulty_score: 450,
    exercise_type: "contextual_choice",
    prompt_es: "Quieres posponer 30 minutos una llamada, NO cancelarla:",
    prompt_en:
      "My previous call is running over — could we ___ our 1-on-1 by half an hour?",
    options: ["push back", "call off", "give up", "turn down"],
    tts_sha256:
      "0000000000000000000000000000000000000000000000000000000000000021",
    tts_text:
      "My previous call is running over — could we push back our 1-on-1 by half an hour?",
  },
  {
    item_id: "b2_n3_ex1",
    node_slug: "b2-speaking-scope-negotiation-03",
    cefr_level: "B2",
    skill_axis: "grammar",
    difficulty_score: 530,
    exercise_type: "contextual_choice",
    prompt_es: "Distingue entre 'compromiso firme' y 'ceder terreno':",
    prompt_en:
      "Delivering zero-downtime reliability is our core ___ to enterprise customers.",
    options: ["commitment", "compromise", "compromising", "promising"],
    tts_sha256:
      "0000000000000000000000000000000000000000000000000000000000000011",
    tts_text:
      "Delivering zero-downtime reliability is our core commitment to enterprise customers.",
  },
  {
    item_id: "c1_n2_ex1",
    node_slug: "c1-grammar-emphatic-inversion-02",
    cefr_level: "C1",
    skill_axis: "grammar",
    difficulty_score: 690,
    exercise_type: "contextual_choice",
    prompt_es: "Inversión enfática C1 al abrir con 'Not only':",
    prompt_en:
      "Not only ___ our Q4 target, but we also expanded gross margin by four points.",
    options: [
      "did we exceed",
      "we exceeded",
      "did we exceeded",
      "exceeded we",
    ],
    tts_sha256:
      "0000000000000000000000000000000000000000000000000000000000000022",
    tts_text:
      "Not only did we exceed our Q4 target, but we also expanded gross margin by four points.",
  },
];

export default function PlacementCatPage() {
  const [token, setToken] = useState<string | null>(null);
  const [phase, setPhase] = useState<"interactive" | "oral_interview" | "done">(
    "interactive",
  );
  const [currentItem, setCurrentItem] = useState<CATItem>(
    () => OFFLINE_CAT_ITEMS[0]!,
  );
  const [stepIndex, setStepIndex] = useState<number>(0);
  const [totalItems, setTotalItems] = useState<number>(8);
  const [difficulty, setDifficulty] = useState<number>(450);
  const [confidenceRadius, setConfidenceRadius] = useState<number>(220);
  const [trace, setTrace] = useState<CATTraceEntry[]>([]);
  const [selectedIdx, setSelectedIdx] = useState<number | null>(null);
  const [typedAnswer, setTypedAnswer] = useState<string>("");
  const [oralPrompt, setOralPrompt] = useState<string>(
    "In 60–90 seconds, tell me briefly about a recent project or challenge at work and one trade-off you managed.",
  );
  const [oralTranscript, setOralTranscript] = useState<string>("");
  const [finalReport, setFinalReport] = useState<CATFinalizeResponse | null>(
    null,
  );
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const itemShownAtRef = useRef<number>(Date.now());

  useEffect(() => {
    const jwt = getStoredToken();
    setToken(jwt);
    if (!jwt) {
      setTotalItems(OFFLINE_CAT_ITEMS.length);
      return;
    }
    void (async () => {
      try {
        const started = await startCatPlacement(jwt);
        setCurrentItem(started.next_item);
        setTotalItems(started.total_interactive_items);
        setDifficulty(started.current_difficulty);
        setConfidenceRadius(started.confidence_radius);
        itemShownAtRef.current = Date.now();
      } catch {
        setTotalItems(OFFLINE_CAT_ITEMS.length);
      }
    })();
  }, []);

  const currentAnswer =
    currentItem.options && selectedIdx !== null
      ? (currentItem.options[selectedIdx] ?? "")
      : typedAnswer;

  const handleStepSubmit = async () => {
    if (!currentAnswer.trim() || isLoading) {
      return;
    }
    setIsLoading(true);
    const elapsedMs = Math.max(300, Date.now() - itemShownAtRef.current);

    try {
      if (token) {
        const res = await submitCatStep(
          {
            item_id: currentItem.item_id,
            user_answer: currentAnswer,
            response_time_ms: elapsedMs,
            current_difficulty: difficulty,
            trace,
          },
          token,
        );
        setDifficulty(res.current_difficulty);
        setConfidenceRadius(res.confidence_radius);
        setTrace(res.trace);
        setStepIndex(res.step_index);
        setSelectedIdx(null);
        setTypedAnswer("");

        if (res.phase === "oral_interview" || !res.next_item) {
          if (res.oral_prompt_en) {
            setOralPrompt(res.oral_prompt_en);
          }
          setPhase("oral_interview");
        } else {
          setCurrentItem(res.next_item);
          itemShownAtRef.current = Date.now();
        }
        return;
      }

      // Offline preview adaptive jump (+80 / -80)
      const hit = selectedIdx === 0;
      const nextDiff = Math.max(80, Math.min(960, difficulty + (hit ? 80 : -80)));
      const nextRadius = Math.max(40, Math.round(confidenceRadius * 0.78));
      const newTrace: CATTraceEntry[] = [
        ...trace,
        {
          item_id: currentItem.item_id,
          skill_axis: currentItem.skill_axis,
          item_difficulty: difficulty,
          is_correct: hit,
          response_time_ms: elapsedMs,
          resulting_difficulty: nextDiff,
        },
      ];
      setDifficulty(nextDiff);
      setConfidenceRadius(nextRadius);
      setTrace(newTrace);
      setSelectedIdx(null);
      setTypedAnswer("");

      const nextIdx = stepIndex + 1;
      setStepIndex(nextIdx);
      if (nextIdx >= OFFLINE_CAT_ITEMS.length) {
        setPhase("oral_interview");
      } else {
        setCurrentItem(OFFLINE_CAT_ITEMS[nextIdx]!);
        itemShownAtRef.current = Date.now();
      }
    } finally {
      setIsLoading(false);
    }
  };

  const handleFinalize = async () => {
    setIsLoading(true);
    try {
      if (token && trace.length > 0) {
        const res = await finalizeCatPlacement(
          {
            trace,
            oral_transcript: oralTranscript,
            duration_seconds: 225,
          },
          token,
        );
        setFinalReport(res);
        setPhase("done");
        return;
      }

      // Preview radar report
      const spokenScore = oralTranscript.trim().length > 35 ? 490 : 320;
      setFinalReport({
        cefr_level: difficulty >= 667 ? "C1" : difficulty >= 501 ? "B2" : "B1",
        skill_vector: {
          listening: Math.min(920, difficulty + 20),
          speaking: spokenScore,
          writing: difficulty,
          grammar: Math.min(940, difficulty + 30),
          lexical_range: difficulty,
          cefr_level:
            difficulty >= 667 ? "C1" : difficulty >= 501 ? "B2" : "B1",
          weekly_history: [],
          updated_at: new Date().toISOString(),
        },
        asymmetries:
          difficulty - spokenScore >= 110
            ? [
                {
                  strongest_axis: "grammar",
                  strongest_score: difficulty + 30,
                  strongest_cefr: "B2",
                  weakest_axis: "speaking",
                  weakest_score: spokenScore,
                  weakest_cefr: "A2",
                  delta_points: difficulty + 30 - spokenScore,
                  recommendation_es:
                    "Detectamos brecha entre tu dominio estructural y tu fluidez hablada. Priorizaremos voz viva en tu 30% de fricción.",
                },
              ]
            : [],
        surpassed_nodes_marked: 12,
        encouraging_summary_es:
          "Calibración psicométrica completada.\nTus primeros bloques omitirán niveles básicos ya superados.",
      });
      setPhase("done");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-dvh bg-obsidian-900 text-slate-100 flex flex-col">
      <header className="sticky top-0 z-30 bg-obsidian-950/95 backdrop-blur-md border-b border-obsidian-800 pt-safe pl-safe pr-safe">
        <div className="max-w-5xl mx-auto px-4 py-3 flex items-center justify-between gap-3">
          <Link
            href="/"
            className="min-h-[40px] px-3 rounded-xl bg-obsidian-850 border border-obsidian-700 text-xs text-slate-300 flex items-center gap-1.5"
          >
            <ArrowLeft className="w-4 h-4" />
            <span>Tablero</span>
          </Link>

          <div className="flex items-center gap-2 text-xs">
            <Zap className="w-4 h-4 text-fluent-emerald" />
            <span className="font-semibold text-white">
              Diagnóstico Adaptativo CAT (4 min)
            </span>
          </div>

          <span className="text-xs font-mono px-2.5 py-1 rounded-lg bg-obsidian-850 border border-obsidian-700 text-indigo-300">
            {difficulty} ±{confidenceRadius} pts
          </span>
        </div>
      </header>

      <main className="flex-1 max-w-5xl w-full mx-auto px-4 py-6 space-y-6">
        {/* Live Psychometric Calibration Bar */}
        <div className="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-4 space-y-2">
          <div className="flex justify-between text-xs text-slate-400">
            <span>
              {phase === "interactive"
                ? `Fase 1/2 · Calibración Adaptiva (${stepIndex + 1}/${totalItems})`
                : phase === "oral_interview"
                  ? "Fase 2/2 · Muestra Oral Diagnóstica (90s)"
                  : "Calibración Completada"}
            </span>
            <span className="font-mono text-fluent-emerald">
              Ancla activa: {difficulty} / 1000
            </span>
          </div>
          <div className="h-2.5 rounded-full bg-obsidian-950 overflow-hidden relative">
            <div
              className="h-full rounded-full bg-gradient-to-r from-fluent-indigo to-fluent-emerald transition-all duration-300"
              style={{ width: `${Math.min(100, Math.max(8, difficulty / 10))}%` }}
            />
          </div>
        </div>

        {phase === "interactive" && (
          <div className="rounded-3xl bg-obsidian-850 border border-obsidian-700 p-6 space-y-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono px-2.5 py-1 rounded-lg bg-obsidian-900 border border-obsidian-700 text-slate-300">
                Eje: {currentItem.skill_axis} · Banda sonda {currentItem.cefr_level}
              </span>
              <button
                type="button"
                onClick={() =>
                  void playTtsAudio(currentItem.tts_sha256, currentItem.tts_text)
                }
                className="min-h-[40px] px-3 rounded-xl bg-obsidian-900 border border-obsidian-700 text-xs flex items-center gap-1.5 text-slate-200"
              >
                <Volume2 className="w-4 h-4 text-fluent-emerald" />
                <span>Audio</span>
              </button>
            </div>

            <p className="text-sm text-slate-300">{currentItem.prompt_es}</p>
            <div className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-4 text-base sm:text-lg font-semibold text-white">
              {currentItem.masked_sentence_en ?? currentItem.prompt_en}
            </div>

            {currentItem.options ? (
              <div className="grid gap-2.5">
                {currentItem.options.map((opt, idx) => (
                  <button
                    key={opt}
                    type="button"
                    onClick={() => setSelectedIdx(idx)}
                    className={`min-h-[54px] px-4 rounded-2xl border text-left flex items-center justify-between transition ${
                      selectedIdx === idx
                        ? "bg-fluent-indigo/25 border-fluent-indigo text-white"
                        : "bg-obsidian-900 hover:bg-obsidian-800 border-obsidian-700 text-slate-200"
                    }`}
                  >
                    <span className="text-sm sm:text-base font-medium">
                      {opt}
                    </span>
                    <kbd className="w-7 h-7 rounded-lg bg-obsidian-850 border border-obsidian-700 text-xs font-mono flex items-center justify-center text-slate-400">
                      {idx + 1}
                    </kbd>
                  </button>
                ))}
              </div>
            ) : (
              <input
                type="text"
                value={typedAnswer}
                onChange={(e) => setTypedAnswer(e.target.value)}
                placeholder="Escribe tu respuesta en inglés..."
                className="w-full min-h-[54px] px-4 rounded-2xl bg-obsidian-900 border border-obsidian-700 text-base text-white focus:outline-none focus:border-fluent-emerald"
              />
            )}

            <button
              type="button"
              disabled={!currentAnswer.trim() || isLoading}
              onClick={() => void handleStepSubmit()}
              className="w-full min-h-[52px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-sm flex items-center justify-center gap-2 disabled:opacity-40"
            >
              <span>Siguiente Sonda Adaptativa</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        )}

        {phase === "oral_interview" && (
          <div className="rounded-3xl bg-obsidian-850 border border-obsidian-700 p-6 space-y-5">
            <div className="flex items-center gap-2.5 text-fluent-emerald">
              <Mic className="w-5 h-5" />
              <h2 className="text-lg font-bold text-white">
                Entrevista Diagnóstica Breve (90 segundos)
              </h2>
            </div>
            <p className="text-xs text-slate-300 leading-relaxed">
              Sin presión: si te bloqueas en una palabra puedes apoyarte
              puntualmente en español sin castigar tu confianza.
            </p>
            <div className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-4 text-sm sm:text-base text-white font-medium">
              “{oralPrompt}”
            </div>

            <textarea
              rows={4}
              value={oralTranscript}
              onChange={(e) => setOralTranscript(e.target.value)}
              placeholder="Dicta con el micrófono de tu dispositivo o resume aquí tu respuesta en inglés (ej. 'Over the past year I've led our cloud migration; although timelines were tight...')"
              className="w-full p-4 rounded-2xl bg-obsidian-900 border border-obsidian-700 text-base text-white focus:outline-none focus:border-fluent-emerald"
            />

            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                disabled={isLoading}
                onClick={() => void handleFinalize()}
                className="flex-1 min-h-[52px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-sm flex items-center justify-center gap-2"
              >
                <Sparkles className="w-4 h-4" />
                <span>
                  {isLoading
                    ? "Calculando Vectores..."
                    : "Calcular mis 5 Vectores CEFR"}
                </span>
              </button>
            </div>
          </div>
        )}

        {phase === "done" && finalReport && (
          <div className="grid grid-cols-1 md:grid-cols-12 gap-6">
            <div className="md:col-span-6 rounded-3xl bg-obsidian-850 border border-obsidian-700 p-6 flex flex-col items-center justify-center space-y-4">
              <span className="px-3.5 py-1 rounded-full bg-fluent-emerald/15 border border-fluent-emerald/40 text-fluent-emerald text-xs font-bold">
                Nivel Consolidado: {finalReport.cefr_level}
              </span>
              <SkillRadarChart vector={finalReport.skill_vector} size={260} />
              <p className="text-xs text-slate-300 text-center whitespace-pre-line">
                {finalReport.encouraging_summary_es}
              </p>
            </div>

            <div className="md:col-span-6 rounded-3xl bg-obsidian-850 border border-obsidian-700 p-6 space-y-4">
              <h3 className="text-lg font-bold text-white">
                Diagnóstico de Brechas y Nodos Superados
              </h3>
              <div className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-4 flex items-center gap-3 text-xs text-slate-200">
                <CheckCircle2 className="w-5 h-5 text-fluent-emerald shrink-0" />
                <span>
                  Marcamos{" "}
                  <strong>{finalReport.surpassed_nodes_marked} nodos previos</strong>{" "}
                  como superados para llevarte directo a tu zona de crecimiento.
                </span>
              </div>

              {finalReport.asymmetries.map((asym) => (
                <div
                  key={`${asym.strongest_axis}-${asym.weakest_axis}`}
                  className="rounded-2xl bg-fluent-indigo/15 border border-fluent-indigo/40 p-4 space-y-1 text-xs"
                >
                  <p className="font-bold text-indigo-200">
                    Asimetría Detectada ({asym.strongest_cefr} vs{" "}
                    {asym.weakest_cefr})
                  </p>
                  <p className="text-slate-200 leading-relaxed">
                    {asym.recommendation_es}
                  </p>
                </div>
              ))}

              <Link
                href="/session"
                className="w-full min-h-[52px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-sm flex items-center justify-center gap-2"
              >
                <span>Iniciar mi Primera Sesión Diaria (10 min)</span>
                <ArrowRight className="w-4 h-4" />
              </Link>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
