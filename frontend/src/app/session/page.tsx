"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Clock,
  Mic,
  PenTool,
  PhoneCall,
  PhoneOff,
  Sparkles,
  Volume2,
} from "lucide-react";
import SkillRadarChart from "@/components/SkillRadarChart";
import {
  buildPreviewDashboard,
  buildPreviewPracticeNode,
  completePracticeSession,
  evaluateOfflineSubmission,
  fetchPracticeNode,
  getStoredToken,
  playTtsAudio,
  requestSessionPlan,
  submitPracticeItem,
} from "@/lib/api/client";
import { evaluateWritingSubmission } from "@/lib/api/phase3";
import { LiveVoiceSession } from "@/lib/audio/live-voice-session";
import type {
  CurriculumNode,
  PlannedItem,
  SkillVector,
  WritingEvaluation,
} from "@/types/api";

type ChainedStage =
  | "error_rescue_2m"
  | "new_node_3m"
  | "live_voice_3m"
  | "writing_2m"
  | "daily_summary";

const STAGE_META: ReadonlyArray<{
  id: ChainedStage;
  label: string;
  alloc: string;
}> = [
  { id: "error_rescue_2m", label: "1. Repaso Errores", alloc: "2m" },
  { id: "new_node_3m", label: "2. Nodo Nuevo (0ms)", alloc: "3m" },
  { id: "live_voice_3m", label: "3. Conversación Live", alloc: "3m" },
  { id: "writing_2m", label: "4. Reto Escrito", alloc: "2m" },
];

export default function ChainedDailySessionPage() {
  const [token, setToken] = useState<string | null>(null);
  const [stage, setStage] = useState<ChainedStage>("error_rescue_2m");
  const [elapsedSec, setElapsedSec] = useState<number>(0);
  const [earlyExitTriggered, setEarlyExitTriggered] = useState<boolean>(false);

  // Stage 1 & 2 state
  const [rescueItems, setRescueItems] = useState<PlannedItem[]>([
    {
      item_key: "err_depend_on_preposition",
      zone: "friction_i_plus_1",
      target_modality: "spoken",
      prompt_en: "The Q3 timeline depends heavily on API readiness.",
      explanation_es: "En inglés siempre es 'depend on' (jamás 'depend of').",
      cefr_level: "B2",
    },
  ]);
  const [node, setNode] = useState<CurriculumNode>(() =>
    buildPreviewPracticeNode(),
  );
  const [exIdx, setExIdx] = useState<number>(0);
  const [choiceIdx, setChoiceIdx] = useState<number | null>(null);
  const [typedVal, setTypedVal] = useState<string>("");
  const [exFeedback, setExFeedback] = useState<string | null>(null);
  const [correctExercises, setCorrectExercises] = useState<number>(0);

  // Stage 3 Live Voice state
  const [voiceConnected, setVoiceConnected] = useState<boolean>(false);
  const [completedMissions, setCompletedMissions] = useState<number[]>([]);
  const [voiceUtterance, setVoiceUtterance] = useState<string>("");
  const voiceRef = useRef<LiveVoiceSession | null>(null);

  // Stage 4 Writing state
  const [writingDraft, setWritingDraft] = useState<string>("");
  const [writingEval, setWritingEval] = useState<WritingEvaluation | null>(
    null,
  );

  // Stage 5 Summary Vector
  const [finalVector, setFinalVector] = useState<SkillVector>(
    () => buildPreviewDashboard().skill_vector,
  );

  // Restore accumulated 10-minute block progress after brief iOS/Android sleep or Wi-Fi -> 5G handoff
  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    try {
      const saved = window.sessionStorage.getItem("left_fluent_10m_state_v1");
      if (saved) {
        const parsed = JSON.parse(saved) as {
          stage?: ChainedStage;
          elapsedSec?: number;
          exIdx?: number;
          correctExercises?: number;
          completedMissions?: number[];
          writingDraft?: string;
        };
        if (parsed.stage && parsed.stage !== "daily_summary") {
          setStage(parsed.stage);
          setElapsedSec(parsed.elapsedSec ?? 0);
          setExIdx(parsed.exIdx ?? 0);
          setCorrectExercises(parsed.correctExercises ?? 0);
          setCompletedMissions(parsed.completedMissions ?? []);
          setWritingDraft(parsed.writingDraft ?? "");
        }
      }
    } catch {
      // Ignore corrupt storage
    }
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    if (stage === "daily_summary") {
      window.sessionStorage.removeItem("left_fluent_10m_state_v1");
      return;
    }
    window.sessionStorage.setItem(
      "left_fluent_10m_state_v1",
      JSON.stringify({
        stage,
        elapsedSec,
        exIdx,
        correctExercises,
        completedMissions,
        writingDraft,
      }),
    );
  }, [
    completedMissions,
    correctExercises,
    elapsedSec,
    exIdx,
    stage,
    writingDraft,
  ]);

  useEffect(() => {
    const jwt = getStoredToken();
    setToken(jwt);
    if (!jwt) {
      return;
    }
    const syncPlan = async () => {
      try {
        const plan = await requestSessionPlan(10, jwt);
        const rescueBlock = plan.blocks.find(
          (b) => b.block_type === "error_rescue",
        );
        if (rescueBlock && rescueBlock.items.length > 0) {
          setRescueItems(rescueBlock.items);
        }
        const slug =
          plan.blocks.find((b) => Boolean(b.node_slug))?.node_slug ??
          "b2-speaking-scope-negotiation-03";
        const detail = await fetchPracticeNode(slug);
        setNode(detail.node);
      } catch {
        // Keep local 0ms node during temporary offline handoff
      }
    };
    void syncPlan();
    const onOnline = () => void syncPlan();
    window.addEventListener("online", onOnline);

    return () => {
      window.removeEventListener("online", onOnline);
      void voiceRef.current?.stop();
    };
  }, []);

  useEffect(() => {
    if (stage === "daily_summary") {
      return;
    }
    const id = window.setInterval(() => setElapsedSec((s) => s + 1), 1000);
    return () => window.clearInterval(id);
  }, [stage]);

  const finishAndPersist = async (isOneMinExit: boolean) => {
    await voiceRef.current?.stop();
    const modeUsed = isOneMinExit ? "early_exit_1m" : "standard_10m";
    if (token) {
      try {
        await completePracticeSession(
          {
            session_type: modeUsed,
            duration_seconds: Math.max(10, elapsedSec),
            items_completed: correctExercises + 2,
            correct_count: correctExercises + 1,
            node_slug: node.node_slug,
          },
          token,
        );
      } catch {
        // Non-blocking
      }
    }
    setEarlyExitTriggered(isOneMinExit);
    setStage("daily_summary");
  };

  const activeNodeExercises = node.exercises.slice(0, 3);
  const currentEx = activeNodeExercises[exIdx];

  const handleCheckNodeExercise = async () => {
    if (!currentEx) {
      return;
    }
    const ans =
      currentEx.options && choiceIdx !== null
        ? (currentEx.options[choiceIdx] ?? "")
        : typedVal;
    if (!ans.trim()) {
      return;
    }

    if (token) {
      try {
        const res = await submitPracticeItem(
          {
            node_id: node.node_slug,
            item_id: currentEx.item_id,
            user_answer: ans,
          },
          token,
        );
        setFinalVector(res.skill_vector);
        if (res.is_correct) {
          setCorrectExercises((c) => c + 1);
        }
        setExFeedback(
          res.is_correct
            ? `✓ Correcto (${res.verified_modality})`
            : `→ ${res.canonical_answer}\n${res.explanation_es}`,
        );
        return;
      } catch {
        // Fallback offline check
      }
    }

    const ok = evaluateOfflineSubmission(currentEx, ans);
    if (ok) {
      setCorrectExercises((c) => c + 1);
    }
    setExFeedback(
      ok
        ? "✓ Correcto"
        : `→ ${currentEx.canonical_answer}\n${currentEx.explanation_es}`,
    );
  };

  const handleNextExerciseOrStage = () => {
    setExFeedback(null);
    setChoiceIdx(null);
    setTypedVal("");
    if (exIdx + 1 < activeNodeExercises.length) {
      setExIdx((i) => i + 1);
    } else {
      setStage("live_voice_3m");
    }
  };

  const handleStartLiveStage = async () => {
    const lv = new LiveVoiceSession();
    voiceRef.current = lv;
    if (!token) {
      setVoiceConnected(true);
      return;
    }
    try {
      await lv.start({
        token,
        mode: "roleplay_mission",
        nodeSlug: node.node_slug,
        callbacks: {
          onMissionCompleted: (_idx, all) => setCompletedMissions(all),
          onConnectionChange: (open) => setVoiceConnected(open),
        },
      });
      setVoiceConnected(true);
    } catch {
      setVoiceConnected(true);
    }
  };

  const handleSendVoiceStageTurn = (e: React.FormEvent) => {
    e.preventDefault();
    if (!voiceUtterance.trim()) {
      return;
    }
    if (voiceRef.current && token) {
      voiceRef.current.sendTextUtterance(voiceUtterance);
    }
    setCompletedMissions((prev) =>
      prev.length < 3 ? [...prev, prev.length] : prev,
    );
    setVoiceUtterance("");
  };

  const handleEvaluateStage4Writing = async () => {
    if (writingDraft.trim().length < 10) {
      return;
    }
    if (token) {
      try {
        const res = await evaluateWritingSubmission(
          {
            prompt_text: node.writing_prompt_en,
            original_text: writingDraft,
            node_slug: node.node_slug,
          },
          token,
        );
        setWritingEval(res.evaluation);
        setFinalVector(res.skill_vector);
        return;
      } catch {
        // Fallback preview
      }
    }
    setWritingEval({
      direct_fix: writingDraft.trim(),
      native_rewrite:
        "We can ship the core workflow this Friday; having said that, custom exports move to phase two.",
      c1_upgrade:
        "While we remain on track to deliver core functionality by Friday, custom reporting is slated for phase two.",
      rubric: {
        cohesion: 87,
        lexical_richness: 84,
        grammatical_accuracy: 85,
        naturalness: 88,
      },
      coach_summary_es:
        "Cierre escrito evaluado en 3 capas.\nListo para consolidar el resumen diario.",
      detected_errors: [],
      high_value_expressions: [],
    });
  };

  const formatClock = (sec: number) =>
    `${String(Math.floor(sec / 60)).padStart(2, "0")}:${String(sec % 60).padStart(2, "0")}`;

  return (
    <div className="min-h-dvh bg-obsidian-900 text-slate-100 flex flex-col">
      <header className="sticky top-0 z-30 bg-obsidian-950/95 backdrop-blur-md border-b border-obsidian-800 pt-safe pl-safe pr-safe">
        <div className="max-w-6xl mx-auto px-4 py-3 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <Link
              href="/"
              className="min-h-[40px] px-3 rounded-xl bg-obsidian-850 border border-obsidian-700 text-xs text-slate-300 flex items-center gap-1.5"
            >
              <ArrowLeft className="w-4 h-4" />
              <span>Salir</span>
            </Link>

            <div className="flex items-center gap-2 text-xs font-mono text-slate-300">
              <Clock className="w-3.5 h-3.5 text-fluent-emerald" />
              <span>{formatClock(elapsedSec)} / 10:00</span>
            </div>

            {stage !== "daily_summary" && (
              <button
                type="button"
                onClick={() => void finishAndPersist(true)}
                className="min-h-[40px] px-3 rounded-xl bg-obsidian-850 hover:border-fluent-amber border border-obsidian-700 text-xs font-semibold text-fluent-amber"
              >
                Cerrar sesión en 1 min
              </button>
            )}
          </div>

          {/* 4-Stage Chained Progress Stepper */}
          {stage !== "daily_summary" && (
            <div className="grid grid-cols-4 gap-1.5">
              {STAGE_META.map((s) => {
                const active = stage === s.id;
                return (
                  <div
                    key={s.id}
                    className={`rounded-xl px-2.5 py-1.5 text-[11px] font-medium border text-center truncate ${
                      active
                        ? "bg-fluent-emerald/20 border-fluent-emerald text-fluent-emerald font-bold"
                        : "bg-obsidian-900 border-obsidian-800 text-slate-400"
                    }`}
                  >
                    {s.label} ({s.alloc})
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </header>

      <main className="flex-1 max-w-4xl w-full mx-auto px-4 py-6">
        {/* STAGE 1: 2m Repaso Errores */}
        {stage === "error_rescue_2m" && (
          <div className="rounded-3xl bg-obsidian-850 border border-obsidian-700 p-6 space-y-5">
            <div>
              <p className="text-xs uppercase tracking-wider text-fluent-amber font-semibold">
                Bloque 1 · 2 Minutos · Rescate Quirúrgico
              </p>
              <h2 className="text-xl font-bold text-white">
                Activación de Error Ledger y Vencidos FSRS
              </h2>
            </div>

            <div className="space-y-3">
              {rescueItems.map((item) => (
                <div
                  key={item.item_key}
                  className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-4 space-y-1.5"
                >
                  <p className="text-base font-semibold text-fluent-emerald">
                    “{item.prompt_en}”
                  </p>
                  <p className="text-xs text-slate-300 whitespace-pre-line">
                    {item.explanation_es}
                  </p>
                </div>
              ))}
            </div>

            <button
              type="button"
              onClick={() => setStage("new_node_3m")}
              className="w-full min-h-[52px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-sm flex items-center justify-center gap-2"
            >
              <span>Continuar a Nodo Curricular Nuevo (3m)</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* STAGE 2: 3m Nodo Nuevo (0ms DB) */}
        {stage === "new_node_3m" && currentEx && (
          <div className="rounded-3xl bg-obsidian-850 border border-obsidian-700 p-6 space-y-5">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-xs uppercase tracking-wider text-fluent-emerald font-semibold">
                  Bloque 2 · 3 Minutos · Nodo 0 ms ({exIdx + 1}/
                  {activeNodeExercises.length})
                </p>
                <h2 className="text-lg font-bold text-white">{node.title}</h2>
              </div>
              <button
                type="button"
                onClick={() =>
                  void playTtsAudio(currentEx.tts_sha256, currentEx.tts_text)
                }
                className="min-h-[40px] px-3 rounded-xl bg-obsidian-900 border border-obsidian-700 text-xs flex items-center gap-1.5"
              >
                <Volume2 className="w-4 h-4 text-fluent-emerald" />
                <span>Audio</span>
              </button>
            </div>

            <p className="text-sm text-slate-300">{currentEx.prompt_es}</p>
            <div className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-4 text-base font-semibold text-white">
              {currentEx.masked_sentence_en ?? currentEx.prompt_en}
            </div>

            {currentEx.options ? (
              <div className="grid gap-2">
                {currentEx.options.map((opt, idx) => (
                  <button
                    key={opt}
                    type="button"
                    disabled={Boolean(exFeedback)}
                    onClick={() => setChoiceIdx(idx)}
                    className={`min-h-[50px] px-4 rounded-xl border text-left text-sm font-medium ${
                      choiceIdx === idx
                        ? "bg-fluent-indigo/25 border-fluent-indigo text-white"
                        : "bg-obsidian-900 border-obsidian-700 text-slate-200"
                    }`}
                  >
                    {opt}
                  </button>
                ))}
              </div>
            ) : (
              <input
                type="text"
                disabled={Boolean(exFeedback)}
                value={typedVal}
                onChange={(e) => setTypedVal(e.target.value)}
                placeholder="Escribe tu respuesta en inglés..."
                className="w-full min-h-[50px] px-4 rounded-xl bg-obsidian-900 border border-obsidian-700 text-base text-white"
              />
            )}

            {exFeedback && (
              <div className="rounded-2xl bg-obsidian-900 border border-fluent-emerald/40 p-4 text-xs text-slate-200 whitespace-pre-line">
                {exFeedback}
              </div>
            )}

            {!exFeedback ? (
              <button
                type="button"
                onClick={() => void handleCheckNodeExercise()}
                className="w-full min-h-[52px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-sm"
              >
                Validar Micro-Ejercicio
              </button>
            ) : (
              <button
                type="button"
                onClick={handleNextExerciseOrStage}
                className="w-full min-h-[52px] rounded-2xl bg-white text-obsidian-950 font-bold text-sm flex items-center justify-center gap-2"
              >
                <span>
                  {exIdx + 1 < activeNodeExercises.length
                    ? "Siguiente"
                    : "Pasar a Conversación Live (3m)"}
                </span>
                <ArrowRight className="w-4 h-4" />
              </button>
            )}
          </div>
        )}

        {/* STAGE 3: 3m Conversación Live */}
        {stage === "live_voice_3m" && (
          <div className="rounded-3xl bg-obsidian-850 border border-obsidian-700 p-6 space-y-5">
            <div>
              <p className="text-xs uppercase tracking-wider text-indigo-300 font-semibold">
                Bloque 3 · 3 Minutos · Conversación Viva
              </p>
              <h2 className="text-xl font-bold text-white">
                Activa el Nodo en Voz Real (3 Misiones)
              </h2>
            </div>

            <div className="space-y-2">
              {node.missions_es.map((m, idx) => (
                <div
                  key={m}
                  className={`rounded-2xl p-3.5 border text-xs flex items-center gap-2.5 ${
                    completedMissions.includes(idx)
                      ? "bg-fluent-emerald/15 border-fluent-emerald text-white"
                      : "bg-obsidian-900 border-obsidian-800 text-slate-300"
                  }`}
                >
                  <CheckCircle2 className="w-4 h-4 text-fluent-emerald shrink-0" />
                  <span>{m}</span>
                </div>
              ))}
            </div>

            {!voiceConnected ? (
              <button
                type="button"
                onClick={() => void handleStartLiveStage()}
                className="w-full min-h-[52px] rounded-2xl bg-fluent-indigo hover:bg-indigo-500 text-white font-bold text-sm flex items-center justify-center gap-2"
              >
                <PhoneCall className="w-4 h-4" />
                <span>Conectar Audio Bidireccional (PCM 16kHz)</span>
              </button>
            ) : (
              <div className="space-y-3">
                <div className="flex items-center justify-between rounded-2xl bg-obsidian-900 border border-fluent-emerald/40 px-4 py-3 text-xs">
                  <span className="flex items-center gap-2 text-fluent-emerald font-semibold">
                    <Mic className="w-4 h-4 animate-pulse" />
                    Sesión Live Activa · Barge-In Habilitado
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      void voiceRef.current?.stop();
                      setVoiceConnected(false);
                    }}
                    className="text-rose-300 flex items-center gap-1"
                  >
                    <PhoneOff className="w-3.5 h-3.5" />
                    <span>Pausar</span>
                  </button>
                </div>

                <form onSubmit={handleSendVoiceStageTurn} className="flex gap-2">
                  <input
                    type="text"
                    value={voiceUtterance}
                    onChange={(e) => setVoiceUtterance(e.target.value)}
                    placeholder="Habla al micrófono o escribe turno rápido para verificar misión..."
                    className="flex-1 min-h-[46px] px-3.5 rounded-xl bg-obsidian-900 border border-obsidian-700 text-base text-white"
                  />
                  <button
                    type="submit"
                    className="px-4 rounded-xl bg-obsidian-800 border border-obsidian-700 text-xs font-semibold"
                  >
                    Enviar
                  </button>
                </form>
              </div>
            )}

            <button
              type="button"
              onClick={() => {
                void voiceRef.current?.stop();
                setStage("writing_2m");
              }}
              className="w-full min-h-[52px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-sm flex items-center justify-center gap-2"
            >
              <span>Continuar al Reto Escrito Final (2m)</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* STAGE 4: 2m Reto Escrito */}
        {stage === "writing_2m" && (
          <div className="rounded-3xl bg-obsidian-850 border border-obsidian-700 p-6 space-y-5">
            <div className="flex items-center gap-2 text-fluent-emerald">
              <PenTool className="w-4 h-4" />
              <p className="text-xs uppercase tracking-wider font-semibold">
                Bloque 4 · 2 Minutos · Consolidación Escrita en 3 Capas
              </p>
            </div>

            <p className="text-sm text-slate-200 bg-obsidian-900 border border-obsidian-800 rounded-2xl p-4">
              {node.writing_prompt_en}
            </p>

            <textarea
              rows={5}
              value={writingDraft}
              onChange={(e) => setWritingDraft(e.target.value)}
              placeholder="Escribe tu cierre breve aplicando las estructuras del nodo..."
              className="w-full p-4 rounded-2xl bg-obsidian-900 border border-obsidian-700 text-base text-white"
            />

            {writingEval && (
              <div className="rounded-2xl bg-obsidian-900 border border-fluent-emerald/40 p-4 space-y-2 text-xs">
                <p className="font-bold text-fluent-emerald">
                  Elevación C1 Upgrade:
                </p>
                <p className="text-sm text-white">{writingEval.c1_upgrade}</p>
                <p className="text-slate-400 whitespace-pre-line">
                  {writingEval.coach_summary_es}
                </p>
              </div>
            )}

            {!writingEval ? (
              <button
                type="button"
                disabled={writingDraft.trim().length < 10}
                onClick={() => void handleEvaluateStage4Writing()}
                className="w-full min-h-[52px] rounded-2xl bg-fluent-indigo text-white font-bold text-sm disabled:opacity-40"
              >
                Evaluar Reto Escrito en 3 Capas
              </button>
            ) : (
              <button
                type="button"
                onClick={() => void finishAndPersist(false)}
                className="w-full min-h-[52px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-sm flex items-center justify-center gap-2"
              >
                <Sparkles className="w-4 h-4" />
                <span>Ver Resumen de Mejora Diaria</span>
              </button>
            )}
          </div>
        )}

        {/* STAGE 5: Resumen de Mejora Diaria */}
        {stage === "daily_summary" && (
          <div className="rounded-3xl bg-obsidian-850 border border-obsidian-700 p-7 space-y-6">
            <div className="flex items-center gap-3">
              <div className="w-11 h-11 rounded-2xl bg-fluent-emerald/20 border border-fluent-emerald/40 flex items-center justify-center text-fluent-emerald">
                <Sparkles className="w-5 h-5" />
              </div>
              <div>
                <p className="text-xs uppercase tracking-wider text-fluent-emerald font-semibold">
                  {earlyExitTriggered
                    ? "Cierre en 1 Minuto Guardado sin Penalización"
                    : "Ciclo Diario 10 Minutos Completado"}
                </p>
                <h2 className="text-2xl font-bold text-white">
                  Resumen de Mejora Diaria
                </h2>
              </div>
            </div>

            <SkillRadarChart vector={finalVector} size={250} />

            <div className="grid grid-cols-3 gap-3 text-center text-xs">
              <div className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-3.5">
                <span className="text-slate-400 block">Tiempo Invertido</span>
                <span className="text-lg font-bold text-white">
                  {formatClock(elapsedSec)}
                </span>
              </div>
              <div className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-3.5">
                <span className="text-slate-400 block">Misiones Live</span>
                <span className="text-lg font-bold text-indigo-300">
                  {completedMissions.length}/3
                </span>
              </div>
              <div className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-3.5">
                <span className="text-slate-400 block">Nivel CEFR</span>
                <span className="text-lg font-bold text-fluent-emerald">
                  {finalVector.cefr_level}
                </span>
              </div>
            </div>

            <Link
              href="/"
              className="w-full min-h-[52px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-sm flex items-center justify-center gap-2"
            >
              <span>Volver al Centro de Mando</span>
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        )}
      </main>
    </div>
  );
}
