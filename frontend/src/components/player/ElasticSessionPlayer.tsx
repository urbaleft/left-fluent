"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Clock,
  Keyboard,
  Sparkles,
  Volume2,
} from "lucide-react";
import {
  completePracticeSession,
  evaluateOfflineSubmission,
  playTtsAudio,
  submitPracticeItem,
} from "@/lib/api/client";
import type {
  CurriculumExercise,
  CurriculumNode,
  SessionMode,
  SkillVector,
} from "@/types/api";

interface ElasticSessionPlayerProps {
  node: CurriculumNode;
  initialMode: SessionMode;
  token: string | null;
  onExit: (updatedSkillVector?: SkillVector) => void;
}

interface FeedbackState {
  isCorrect: boolean;
  canonicalAnswer: string;
  explanationEs: string;
  verifiedModality: "passive" | "written";
  errorOccurrences: number;
}

const EXERCISE_BADGE_LABELS: Record<CurriculumExercise["exercise_type"], string> = {
  contextual_choice: "Elige la respuesta correcta",
  sentence_bridge: "Completa la frase",
  listening_cloze: "Escucha y escribe lo que oyes",
  guided_rewrite: "Escríbelo de forma natural",
  active_recall_typing: "Escribe en inglés",
};

export default function ElasticSessionPlayer({
  node,
  initialMode,
  token,
  onExit,
}: ElasticSessionPlayerProps) {
  const [sessionMode, setSessionMode] = useState<SessionMode>(initialMode);
  const [queue, setQueue] = useState<CurriculumExercise[]>(() => {
    if (initialMode === "early_exit_1m") {
      return node.exercises.slice(0, 1);
    }
    if (initialMode === "express_5m") {
      return node.exercises.slice(0, Math.min(4, node.exercises.length));
    }
    return node.exercises;
  });
  const [currentIndex, setCurrentIndex] = useState<number>(0);
  const [showStudyCards, setShowStudyCards] = useState<boolean>(
    () => node.glossary.length > 0 && initialMode !== "early_exit_1m",
  );
  const [studyIndex, setStudyIndex] = useState<number>(0);
  const [selectedOptionIdx, setSelectedOptionIdx] = useState<number | null>(null);
  const [typedAnswer, setTypedAnswer] = useState<string>("");
  const [feedback, setFeedback] = useState<FeedbackState | null>(null);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [elapsedSeconds, setElapsedSeconds] = useState<number>(0);
  const [correctCount, setCorrectCount] = useState<number>(0);
  const [completedSessionSummary, setCompletedSessionSummary] = useState<{
    itemsDone: number;
    correct: number;
    mode: SessionMode;
  } | null>(null);
  const [latestSkillVector, setLatestSkillVector] = useState<
    SkillVector | undefined
  >(undefined);

  // Dynamic iOS virtual keyboard height adjustment
  const [keyboardOffsetPx, setKeyboardOffsetPx] = useState<number>(0);
  const cardShownAtRef = useRef<number>(Date.now());
  const textInputRef = useRef<HTMLInputElement | null>(null);

  const currentExercise: CurriculumExercise | undefined = queue[currentIndex];

  const isChoiceType =
    currentExercise?.exercise_type === "contextual_choice" ||
    currentExercise?.exercise_type === "sentence_bridge";

  // Calm non-punitive elapsed timer
  useEffect(() => {
    if (completedSessionSummary) {
      return;
    }
    const id = window.setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => window.clearInterval(id);
  }, [completedSessionSummary]);

  // Adjust bottom thumb bar dynamically when iOS Safari virtual keyboard rises
  useEffect(() => {
    if (typeof window === "undefined" || !window.visualViewport) {
      return;
    }
    const vv = window.visualViewport;
    const handleResize = () => {
      const overlap = Math.max(
        0,
        window.innerHeight - (vv.height + vv.offsetTop),
      );
      setKeyboardOffsetPx(overlap);
    };
    vv.addEventListener("resize", handleResize);
    vv.addEventListener("scroll", handleResize);
    return () => {
      vv.removeEventListener("resize", handleResize);
      vv.removeEventListener("scroll", handleResize);
    };
  }, []);

  // Auto-play TTS on listening_cloze arrival & focus text input on typing cards
  useEffect(() => {
    if (showStudyCards) {
      return;
    }
    cardShownAtRef.current = Date.now();
    if (!currentExercise) {
      return;
    }
    if (currentExercise.exercise_type === "listening_cloze") {
      void playTtsAudio(currentExercise.tts_sha256, currentExercise.tts_text);
    }
    if (!isChoiceType) {
      window.setTimeout(() => {
        textInputRef.current?.focus();
      }, 40);
    }
  }, [currentExercise, isChoiceType, showStudyCards]);

  const handleReplayAudio = useCallback(
    (speed: "normal" | "slow" = "normal") => {
      if (!currentExercise) {
        return;
      }
      void playTtsAudio(
        currentExercise.tts_sha256,
        currentExercise.tts_text,
        speed,
      );
    },
    [currentExercise],
  );

  const finalizeSession = useCallback(
    async (finalItemsDone: number, finalCorrect: number, modeUsed: SessionMode) => {
      const safeDuration = Math.max(5, elapsedSeconds);
      if (token) {
        try {
          await completePracticeSession(
            {
              session_type: modeUsed,
              duration_seconds: safeDuration,
              items_completed: finalItemsDone,
              correct_count: finalCorrect,
              node_slug: node.node_slug,
            },
            token,
          );
        } catch {
          // Non-blocking if network drops right on exit
        }
      }
      setCompletedSessionSummary({
        itemsDone: finalItemsDone,
        correct: finalCorrect,
        mode: modeUsed,
      });
    },
    [elapsedSeconds, node.node_slug, token],
  );

  // "Cerrar sesión en 1 min": trims remaining queue on the fly to at most 1 final item & logs early_exit_1m
  const handleOneMinuteCleanExit = useCallback(() => {
    setSessionMode("early_exit_1m");
    if (feedback) {
      void finalizeSession(currentIndex + 1, correctCount, "early_exit_1m");
      return;
    }
    setQueue((prev) => prev.slice(0, currentIndex + 1));
  }, [correctCount, currentIndex, feedback, finalizeSession]);

  const currentAnswerValue = useMemo(() => {
    if (!currentExercise) {
      return "";
    }
    if (isChoiceType) {
      if (
        selectedOptionIdx === null ||
        !currentExercise.options ||
        currentExercise.options[selectedOptionIdx] === undefined
      ) {
        return "";
      }
      return currentExercise.options[selectedOptionIdx] ?? "";
    }
    return typedAnswer;
  }, [currentExercise, isChoiceType, selectedOptionIdx, typedAnswer]);

  const handleValidate = useCallback(async () => {
    if (!currentExercise || feedback || isSubmitting) {
      return;
    }
    if (!currentAnswerValue.trim()) {
      return;
    }

    setIsSubmitting(true);
    const responseTimeMs = Math.max(200, Date.now() - cardShownAtRef.current);

    try {
      if (token) {
        const res = await submitPracticeItem(
          {
            node_id: node.node_slug,
            item_id: currentExercise.item_id,
            user_answer: currentAnswerValue,
            response_time_ms: responseTimeMs,
          },
          token,
        );
        setLatestSkillVector(res.skill_vector);
        if (res.is_correct) {
          setCorrectCount((c) => c + 1);
        }
        setFeedback({
          isCorrect: res.is_correct,
          canonicalAnswer: res.canonical_answer,
          explanationEs: res.explanation_es,
          verifiedModality: res.verified_modality,
          errorOccurrences: res.error_occurrences,
        });
      } else {
        const hit = evaluateOfflineSubmission(
          currentExercise,
          currentAnswerValue,
        );
        if (hit) {
          setCorrectCount((c) => c + 1);
        }
        setFeedback({
          isCorrect: hit,
          canonicalAnswer: currentExercise.canonical_answer,
          explanationEs: currentExercise.explanation_es,
          verifiedModality: isChoiceType ? "passive" : "written",
          errorOccurrences: hit ? 0 : 1,
        });
      }
    } catch {
      const hit = evaluateOfflineSubmission(currentExercise, currentAnswerValue);
      if (hit) {
        setCorrectCount((c) => c + 1);
      }
      setFeedback({
        isCorrect: hit,
        canonicalAnswer: currentExercise.canonical_answer,
        explanationEs: currentExercise.explanation_es,
        verifiedModality: isChoiceType ? "passive" : "written",
        errorOccurrences: hit ? 0 : 1,
      });
    } finally {
      setIsSubmitting(false);
    }
  }, [
    currentAnswerValue,
    currentExercise,
    feedback,
    isChoiceType,
    isSubmitting,
    node.node_slug,
    token,
  ]);

  const handleContinue = useCallback(() => {
    if (!feedback) {
      return;
    }
    const nextIdx = currentIndex + 1;
    if (nextIdx >= queue.length) {
      void finalizeSession(queue.length, correctCount, sessionMode);
      return;
    }
    setCurrentIndex(nextIdx);
    setSelectedOptionIdx(null);
    setTypedAnswer("");
    setFeedback(null);
  }, [correctCount, currentIndex, feedback, finalizeSession, queue.length, sessionMode]);

  // 100% Mouseless PC Keyboard Navigation (`1-4` select, `Enter` validate/continue, `R` / `Alt+R` audio)
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (completedSessionSummary || !currentExercise) {
        return;
      }
      const target = event.target as HTMLElement | null;
      const inInput =
        target !== null &&
        (target.tagName === "INPUT" || target.tagName === "TEXTAREA");

      if (event.key === "Enter") {
        event.preventDefault();
        if (feedback) {
          handleContinue();
        } else {
          void handleValidate();
        }
        return;
      }

      if (
        event.altKey &&
        (event.key.toLowerCase() === "r")
      ) {
        event.preventDefault();
        handleReplayAudio();
        return;
      }

      if (!inInput) {
        if (event.key.toLowerCase() === "r") {
          event.preventDefault();
          handleReplayAudio();
          return;
        }
        if (
          !feedback &&
          isChoiceType &&
          currentExercise.options &&
          ["1", "2", "3", "4"].includes(event.key)
        ) {
          const idx = Number(event.key) - 1;
          if (idx >= 0 && idx < currentExercise.options.length) {
            event.preventDefault();
            setSelectedOptionIdx(idx);
          }
        }
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [
    completedSessionSummary,
    currentExercise,
    feedback,
    handleContinue,
    handleReplayAudio,
    handleValidate,
    isChoiceType,
  ]);

  const formatTimer = (sec: number): string => {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  };

  if (completedSessionSummary) {
    return (
      <div className="min-h-dvh bg-obsidian-900 text-slate-100 flex items-center justify-center p-4">
        <div className="w-full max-w-lg rounded-3xl bg-obsidian-850 border border-obsidian-700 p-7 space-y-5 shadow-2xl">
          <div className="w-12 h-12 rounded-2xl bg-fluent-emerald/15 border border-fluent-emerald/40 flex items-center justify-center text-fluent-emerald">
            <Sparkles className="w-6 h-6" />
          </div>
          <div className="space-y-1.5">
            <p className="text-xs uppercase tracking-wider text-fluent-emerald font-semibold">
              {completedSessionSummary.mode === "early_exit_1m"
                ? "Práctica de 1 Minuto Guardada"
                : "¡Lección Completada!"}
            </p>
            <h2 className="text-2xl font-bold text-white">{node.title}</h2>
            <p className="text-sm text-slate-300">
              ¡Excelente trabajo! Todo tu avance de hoy quedó guardado en tu cuenta.
            </p>
          </div>

          <div className="grid grid-cols-3 gap-3 text-center">
            <div className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-3.5">
              <span className="text-xs text-slate-400 block">Aciertos</span>
              <span className="text-xl font-bold text-fluent-emerald">
                {completedSessionSummary.correct} /{" "}
                {completedSessionSummary.itemsDone}
              </span>
            </div>
            <div className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-3.5">
              <span className="text-xs text-slate-400 block">Tiempo Real</span>
              <span className="text-xl font-bold text-white">
                {formatTimer(elapsedSeconds)}
              </span>
            </div>
            <div className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-3.5">
              <span className="text-xs text-slate-400 block">Nivel Nodo</span>
              <span className="text-xl font-bold text-indigo-300">
                {node.cefr_level}
              </span>
            </div>
          </div>

          <button
            type="button"
            onClick={() => onExit(latestSkillVector)}
            className="w-full min-h-[52px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-sm flex items-center justify-center gap-2 hover:brightness-110 transition"
          >
            <span>Volver al Panel Principal</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>
    );
  }

  const activeStudyItem = showStudyCards ? node.glossary[studyIndex] : undefined;
  if (showStudyCards && activeStudyItem) {
    const isLastCard = studyIndex + 1 >= node.glossary.length;
    return (
      <div className="min-h-dvh flex flex-col bg-obsidian-900 text-slate-100">
        <header className="sticky top-0 z-30 bg-obsidian-950/95 border-b border-obsidian-800 pt-safe pl-safe pr-safe">
          <div className="max-w-2xl mx-auto px-4 py-3 flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => onExit(latestSkillVector)}
              className="min-h-[42px] px-3 rounded-xl bg-obsidian-850 hover:bg-obsidian-800 border border-obsidian-700 text-slate-200 flex items-center gap-1.5 text-xs font-semibold"
            >
              <ArrowLeft className="w-4 h-4" />
              <span>Volver</span>
            </button>

            <span className="text-xs font-semibold text-fluent-emerald">
              Frase {studyIndex + 1} de {node.glossary.length}
            </span>

            <button
              type="button"
              onClick={() => setShowStudyCards(false)}
              className="min-h-[42px] px-3 rounded-xl bg-obsidian-850 hover:bg-obsidian-800 border border-obsidian-700 text-slate-300 text-xs"
            >
              Ir a preguntas →
            </button>
          </div>
        </header>

        <main className="flex-1 flex items-center justify-center p-4 pb-10">
          <div className="w-full max-w-lg rounded-3xl bg-obsidian-850 border border-obsidian-700 p-6 sm:p-8 shadow-2xl space-y-6 text-center">
            <p className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
              Primero escucha y aprende esta frase
            </p>

            <div className="space-y-2.5 py-1">
              <h2 className="text-3xl sm:text-4xl font-extrabold text-white">
                {activeStudyItem.lexeme}
              </h2>
              <p className="text-lg sm:text-xl font-semibold text-fluent-emerald">
                Significa: «{activeStudyItem.meaning_es}»
              </p>
              <button
                type="button"
                onClick={() =>
                  void playTtsAudio("", activeStudyItem.lexeme, "slow")
                }
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-obsidian-900 hover:bg-obsidian-800 border border-obsidian-700 text-xs font-semibold text-slate-200 transition"
              >
                <Volume2 className="w-3.5 h-3.5 text-fluent-emerald" />
                <span>Oír solo «{activeStudyItem.lexeme}»</span>
              </button>
            </div>

            <div className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-4 space-y-2.5 text-left">
              <p className="text-xs font-medium text-slate-400">
                Ejemplo en una frase real:
              </p>
              <p className="text-base sm:text-lg font-semibold text-white leading-relaxed">
                “{activeStudyItem.example_en}”
              </p>
              {activeStudyItem.example_es && (
                <div className="pt-2 border-t border-obsidian-800">
                  <p className="text-xs text-slate-400">Traducción al español:</p>
                  <p className="text-sm sm:text-base font-medium text-fluent-emerald leading-relaxed">
                    «{activeStudyItem.example_es}»
                  </p>
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() =>
                  void playTtsAudio(
                    activeStudyItem.tts_sha256,
                    activeStudyItem.example_en,
                    "normal",
                  )
                }
                className="min-h-[54px] px-4 rounded-2xl bg-obsidian-900 hover:bg-obsidian-800 border border-fluent-emerald/50 text-fluent-emerald font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition"
              >
                <Volume2 className="w-5 h-5 shrink-0" />
                <span>🔊 Escuchar normal</span>
              </button>

              <button
                type="button"
                onClick={() =>
                  void playTtsAudio(
                    activeStudyItem.tts_sha256,
                    activeStudyItem.example_en,
                    "slow",
                  )
                }
                className="min-h-[54px] px-4 rounded-2xl bg-obsidian-900 hover:bg-obsidian-800 border border-indigo-400/50 text-indigo-200 font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition"
              >
                <span>🐢 Escuchar más lento</span>
              </button>
            </div>

            <button
              type="button"
              onClick={() => {
                if (isLastCard) {
                  setShowStudyCards(false);
                } else {
                  setStudyIndex((i) => i + 1);
                }
              }}
              className="w-full min-h-[56px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-base flex items-center justify-center gap-2 shadow-lg shadow-fluent-emerald/25 hover:brightness-110 transition"
            >
              <span>
                {isLastCard
                  ? "¡Ya las vi! Empezar a practicar"
                  : "Siguiente frase"}
              </span>
              <ArrowRight className="w-5 h-5" />
            </button>
          </div>
        </main>
      </div>
    );
  }

  if (!currentExercise) {
    return null;
  }

  const progressPct = Math.round(
    ((currentIndex + (feedback ? 1 : 0)) / Math.max(1, queue.length)) * 100,
  );

  return (
    <div className="min-h-dvh flex flex-col bg-obsidian-900 text-slate-100">
      <header className="sticky top-0 z-30 bg-obsidian-950/95 backdrop-blur-md border-b border-obsidian-800 pt-safe pl-safe pr-safe">
        <div className="max-w-7xl mx-auto px-4 py-3 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={() => onExit(latestSkillVector)}
                className="min-h-[40px] px-3 rounded-xl bg-obsidian-850 hover:bg-obsidian-800 border border-obsidian-700 text-slate-200 flex items-center gap-1.5 text-xs font-semibold"
              >
                <ArrowLeft className="w-4 h-4" />
                <span>Volver</span>
              </button>

              <span className="px-2.5 py-1 rounded-lg bg-fluent-indigo/20 border border-fluent-indigo/40 text-indigo-300 text-xs font-semibold">
                {node.cefr_level} · {node.title}
              </span>
            </div>

            <div className="flex items-center gap-2">
              <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-obsidian-850 border border-obsidian-700 text-xs text-slate-300 font-mono">
                <Clock className="w-3.5 h-3.5 text-fluent-emerald" />
                <span>{formatTimer(elapsedSeconds)}</span>
              </div>

              <button
                type="button"
                onClick={handleOneMinuteCleanExit}
                disabled={sessionMode === "early_exit_1m"}
                className={`min-h-[40px] px-3 rounded-xl text-xs font-semibold border transition ${
                  sessionMode === "early_exit_1m"
                    ? "bg-fluent-amber/20 border-fluent-amber text-fluent-amber"
                    : "bg-obsidian-850 hover:border-fluent-amber/70 border-obsidian-700 text-fluent-amber"
                }`}
              >
                {sessionMode === "early_exit_1m"
                  ? "Última pregunta"
                  : "Terminar pronto"}
              </button>
            </div>
          </div>

          {/* Smooth Progress Bar */}
          <div className="flex items-center gap-3">
            <div className="flex-1 h-2 rounded-full bg-obsidian-800 overflow-hidden">
              <div
                className="h-full rounded-full bg-gradient-to-r from-fluent-indigo to-fluent-emerald transition-all duration-300"
                style={{ width: `${progressPct}%` }}
              />
            </div>
            <span className="text-xs font-mono text-slate-400">
              {currentIndex + 1} / {queue.length}
            </span>
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 md:px-6 py-5 pb-36 md:pb-10 grid grid-cols-1 md:grid-cols-12 gap-6">
        {/* Left / Main Interactive Exercise Stage */}
        <section className="md:col-span-7 xl:col-span-8 space-y-5">
          <div className="rounded-3xl bg-obsidian-850 border border-obsidian-700 p-5 sm:p-7 space-y-6 shadow-xl">
            {/* Header Badge + Normal & Slow Audio Triggers */}
            <div className="flex flex-wrap items-center justify-between gap-2.5">
              <span className="px-3 py-1 rounded-full text-xs font-semibold bg-obsidian-900 border border-obsidian-700 text-fluent-emerald">
                {EXERCISE_BADGE_LABELS[currentExercise.exercise_type]}
              </span>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => handleReplayAudio("normal")}
                  className="min-h-[42px] px-3.5 rounded-xl bg-obsidian-900 hover:bg-obsidian-800 border border-fluent-emerald/40 text-xs font-semibold text-fluent-emerald flex items-center gap-1.5 transition"
                >
                  <Volume2 className="w-4 h-4" />
                  <span>Escuchar normal</span>
                </button>

                <button
                  type="button"
                  onClick={() => handleReplayAudio("slow")}
                  className="min-h-[42px] px-3.5 rounded-xl bg-obsidian-900 hover:bg-obsidian-800 border border-indigo-400/40 text-xs font-semibold text-indigo-200 flex items-center gap-1.5 transition"
                >
                  <span>🐢 Más lento</span>
                </button>
              </div>
            </div>

            {/* Spanish Contextual Cue + English Sentence + Full Spanish Translation */}
            <div className="space-y-2.5">
              <p className="text-sm text-slate-300 font-medium">
                {currentExercise.prompt_es}
              </p>

              {/* 1. Sentence Bridge Clause Visualization */}
              {currentExercise.exercise_type === "sentence_bridge" &&
              currentExercise.clause_a &&
              currentExercise.clause_b ? (
                <div className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-4 text-base sm:text-lg font-medium text-white leading-relaxed">
                  <span>{currentExercise.clause_a} </span>
                  <span className="inline-block px-3 py-0.5 mx-1 rounded-lg bg-fluent-indigo/25 border border-fluent-indigo/50 text-indigo-200 font-mono text-sm">
                    {selectedOptionIdx !== null &&
                    currentExercise.options?.[selectedOptionIdx]
                      ? currentExercise.options[selectedOptionIdx]
                      : "___"}
                  </span>
                  <span> {currentExercise.clause_b}</span>
                </div>
              ) : currentExercise.exercise_type === "guided_rewrite" &&
                currentExercise.source_sentence ? (
                /* 2. Guided Rewrite Source Spanglish/Basic Box */
                <div className="space-y-2">
                  <div className="rounded-2xl bg-obsidian-900 border border-fluent-amber/30 p-4">
                    <span className="text-[11px] uppercase tracking-wider text-fluent-amber block mb-1">
                      Frase original a mejorar
                    </span>
                    <p className="text-base sm:text-lg font-medium text-slate-200">
                      “{currentExercise.source_sentence}”
                    </p>
                  </div>
                </div>
              ) : (
                /* 3. Contextual Choice / Listening Cloze / Active Recall Prompt */
                <div className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-4 text-base sm:text-lg font-semibold text-white leading-relaxed">
                  {currentExercise.masked_sentence_en ??
                    currentExercise.prompt_en}
                </div>
              )}

              {currentExercise.sentence_es && (
                <div className="rounded-2xl bg-obsidian-900/70 border border-fluent-emerald/30 px-4 py-3 space-y-0.5">
                  <p className="text-[11px] font-medium text-slate-400">
                    Significado completo en español:
                  </p>
                  <p className="text-sm sm:text-base font-medium text-fluent-emerald leading-relaxed">
                    «{currentExercise.sentence_es}»
                  </p>
                </div>
              )}
            </div>

            {/* Choice Options (`contextual_choice` & `sentence_bridge`) */}
            {isChoiceType && currentExercise.options && (
              <div className="grid grid-cols-1 gap-2.5">
                {currentExercise.options.map((opt, idx) => {
                  const isSelected = selectedOptionIdx === idx;
                  const showCorrect =
                    feedback !== null && idx === currentExercise.correct_index;
                  const showWrong =
                    feedback !== null && isSelected && !feedback.isCorrect;

                  return (
                    <button
                      key={opt}
                      type="button"
                      disabled={feedback !== null}
                      onClick={() => setSelectedOptionIdx(idx)}
                      className={`min-h-[54px] px-4 py-3 rounded-2xl border text-left flex items-center justify-between gap-3 transition-all ${
                        showCorrect
                          ? "bg-fluent-emerald/20 border-fluent-emerald text-white"
                          : showWrong
                            ? "bg-fluent-amber/20 border-fluent-amber text-white"
                            : isSelected
                              ? "bg-fluent-indigo/25 border-fluent-indigo text-white"
                              : "bg-obsidian-900 hover:bg-obsidian-800 border-obsidian-700 text-slate-200"
                      }`}
                    >
                      <span className="text-sm sm:text-base font-medium">
                        {opt}
                      </span>
                      <kbd className="shrink-0 w-7 h-7 rounded-lg bg-obsidian-850 border border-obsidian-700 text-xs font-mono flex items-center justify-center text-slate-400">
                        {idx + 1}
                      </kbd>
                    </button>
                  );
                })}
              </div>
            )}

            {/* Direct Typing Input (`listening_cloze`, `guided_rewrite`, `active_recall_typing`) */}
            {!isChoiceType && (
              <div className="space-y-2.5">
                <input
                  ref={textInputRef}
                  type="text"
                  disabled={feedback !== null}
                  value={typedAnswer}
                  onChange={(e) => setTypedAnswer(e.target.value)}
                  placeholder="Escribe aquí en inglés..."
                  autoCapitalize="none"
                  autoCorrect="off"
                  spellCheck={false}
                  className="w-full min-h-[54px] px-4 rounded-2xl bg-obsidian-900 border border-obsidian-700 text-base text-white placeholder:text-slate-500 focus:outline-none focus:border-fluent-emerald"
                />
                {feedback === null &&
                  currentExercise.accepted_answers &&
                  currentExercise.accepted_answers.length > 0 && (
                    <button
                      type="button"
                      onClick={() =>
                        setTypedAnswer(currentExercise.accepted_answers?.[0] ?? "")
                      }
                      className="text-xs font-medium text-indigo-300 hover:text-white underline underline-offset-4"
                    >
                      💡 ¿No sabes cómo se escribe? Toca aquí para ver la respuesta
                    </button>
                  )}
              </div>
            )}

            {/* Instant Feedback Card (Emerald Hit / Amber Miss + 2-Line Spanish Explanation) */}
            {feedback && (
              <div
                className={`rounded-2xl p-4 border space-y-2 transition-all ${
                  feedback.isCorrect
                    ? "bg-fluent-emerald/15 border-fluent-emerald/50"
                    : "bg-fluent-amber/15 border-fluent-amber/50"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    {feedback.isCorrect ? (
                      <CheckCircle2 className="w-5 h-5 text-fluent-emerald shrink-0" />
                    ) : (
                      <AlertTriangle className="w-5 h-5 text-fluent-amber shrink-0" />
                    )}
                    <span className="text-sm font-bold text-white">
                      {feedback.isCorrect
                        ? feedback.verifiedModality === "written"
                          ? "¡Excelente! Lo escribiste perfecto"
                          : "¡Muy bien! Respuesta correcta"
                        : "Casi — mira cómo se dice y lo repasaremos pronto"}
                    </span>
                  </div>
                </div>

                {!feedback.isCorrect && (
                  <p className="text-sm text-white font-medium">
                    Forma nativa:{" "}
                    <span className="text-fluent-emerald">
                      {feedback.canonicalAnswer}
                    </span>
                  </p>
                )}

                <p className="text-xs sm:text-sm text-slate-200 whitespace-pre-line leading-relaxed pt-0.5">
                  {feedback.explanationEs}
                </p>
              </div>
            )}

            {/* Desktop / Tablet Action Button */}
            <div className="hidden md:flex justify-end pt-2">
              {!feedback ? (
                <button
                  type="button"
                  disabled={!currentAnswerValue.trim() || isSubmitting}
                  onClick={() => void handleValidate()}
                  className="min-h-[50px] px-7 rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-sm flex items-center gap-2 disabled:opacity-40 hover:brightness-110 transition"
                >
                  <span>{isSubmitting ? "Validando..." : "Validar Respuesta"}</span>
                  <kbd className="text-[11px] px-1.5 py-0.5 rounded bg-black/20">
                    Enter
                  </kbd>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={handleContinue}
                  className="min-h-[50px] px-7 rounded-2xl bg-white text-obsidian-950 font-bold text-sm flex items-center gap-2 hover:bg-slate-200 transition"
                >
                  <span>
                    {currentIndex + 1 >= queue.length
                      ? "Finalizar Lección"
                      : "Siguiente Pregunta"}
                  </span>
                  <ArrowRight className="w-4 h-4" />
                </button>
              )}
            </div>
          </div>
        </section>

        {/* Right Companion Panel: Lesson Vocabulary + Helpful Tips */}
        <aside className="md:col-span-5 xl:col-span-4 space-y-5">
          <div className="rounded-3xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-3.5">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <BookOpen className="w-4 h-4 text-fluent-emerald" />
              <span>Palabras de esta Lección</span>
            </h3>
            <div className="space-y-2.5">
              {node.glossary.map((entry) => (
                <div
                  key={entry.lexeme}
                  className="w-full text-left rounded-2xl bg-obsidian-900 border border-obsidian-800 p-3.5 space-y-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-fluent-emerald">
                      {entry.lexeme}
                    </span>
                    <span className="text-[11px] text-slate-300 font-medium">
                      {entry.meaning_es}
                    </span>
                  </div>
                  <p className="text-xs text-white leading-relaxed">
                    “{entry.example_en}”
                  </p>
                  {entry.example_es && (
                    <p className="text-xs text-fluent-emerald/90 leading-relaxed">
                      «{entry.example_es}»
                    </p>
                  )}
                  <div className="flex items-center gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() =>
                        void playTtsAudio(
                          entry.tts_sha256,
                          entry.example_en,
                          "normal",
                        )
                      }
                      className="px-2.5 py-1 rounded-lg bg-obsidian-850 hover:bg-obsidian-800 border border-obsidian-700 text-[11px] font-semibold text-slate-200"
                    >
                      🔊 Normal
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        void playTtsAudio(
                          entry.tts_sha256,
                          entry.example_en,
                          "slow",
                        )
                      }
                      className="px-2.5 py-1 rounded-lg bg-obsidian-850 hover:bg-obsidian-800 border border-indigo-400/40 text-[11px] font-semibold text-indigo-200"
                    >
                      🐢 Lento
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-3xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-3">
            <h3 className="text-sm font-semibold text-white">
              Consejos Rápidos
            </h3>
            <div className="space-y-2">
              {node.grammar_notes_es.map((note) => (
                <p
                  key={note}
                  className="text-xs text-slate-300 bg-obsidian-900 border border-obsidian-800 rounded-xl p-3 leading-relaxed whitespace-pre-line"
                >
                  {note}
                </p>
              ))}
            </div>
          </div>

          <div className="hidden xl:block rounded-3xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-2.5 text-xs text-slate-300">
            <div className="flex items-center gap-2 font-semibold text-white">
              <Keyboard className="w-4 h-4 text-indigo-300" />
              <span>Control PC 100% Sin Mouse</span>
            </div>
            <p className="text-slate-400">
              <kbd className="px-1.5 py-0.5 rounded bg-obsidian-900">1–4</kbd>{" "}
              elegir ·{" "}
              <kbd className="px-1.5 py-0.5 rounded bg-obsidian-900">Enter</kbd>{" "}
              validar/avanzar ·{" "}
              <kbd className="px-1.5 py-0.5 rounded bg-obsidian-900">R</kbd> /{" "}
              <kbd className="px-1.5 py-0.5 rounded bg-obsidian-900">Alt+R</kbd>{" "}
              repetir audio.
            </p>
          </div>
        </aside>
      </main>

      {/* Mobile / iPhone Fixed Thumb-Zone Action Bar (lifts dynamically with iOS virtual keyboard) */}
      <div
        style={{ bottom: `${keyboardOffsetPx}px` }}
        className="md:hidden fixed inset-x-0 z-40 bg-obsidian-950/95 backdrop-blur-lg border-t border-obsidian-800 px-4 pt-3 pb-safe transition-all duration-150"
      >
        {!feedback ? (
          <button
            type="button"
            disabled={!currentAnswerValue.trim() || isSubmitting}
            onClick={() => void handleValidate()}
            className="w-full min-h-[54px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-base disabled:opacity-40 active:scale-[0.99]"
          >
            {isSubmitting ? "Validando..." : "Validar Respuesta"}
          </button>
        ) : (
          <button
            type="button"
            onClick={handleContinue}
            className="w-full min-h-[54px] rounded-2xl bg-white text-obsidian-950 font-bold text-base flex items-center justify-center gap-2 active:scale-[0.99]"
          >
            <span>
              {currentIndex + 1 >= queue.length
                ? "Guardar y Cerrar"
                : "Continuar"}
            </span>
            <ArrowRight className="w-4 h-4" />
          </button>
        )}
      </div>
    </div>
  );
}
