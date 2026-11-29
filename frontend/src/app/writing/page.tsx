"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  BookmarkPlus,
  Check,
  PenTool,
  Sparkles,
} from "lucide-react";
import { getStoredToken } from "@/lib/api/client";
import {
  evaluateWritingSubmission,
  savePhraseToSrs,
} from "@/lib/api/phase3";
import type { WritingEvaluation } from "@/types/api";

const SUGGESTED_CONNECTORS = [
  "having said that",
  "nonetheless",
  "albeit",
  "whereas",
  "despite",
  "insofar as",
] as const;

const PROMPTS_BY_BAND = [
  {
    band: "B1/B2",
    prompt:
      "Draft an 85-word email to a regional director explaining what your team can ship this sprint, why custom reporting moves to phase two, and how you will keep them updated.",
  },
  {
    band: "C1",
    prompt:
      "Write a 110-word executive briefing evaluating a vendor proposal: acknowledge its speed advantages while recommending a staged security pilot first.",
  },
  {
    band: "C2",
    prompt:
      "Compose a 120-word board memo recommending pausing an acquisition target until regulatory clarity improves, maintaining diplomatic precision.",
  },
] as const;

export default function ProgressiveWritingStudioPage() {
  const [selectedPromptIdx, setSelectedPromptIdx] = useState<number>(1);
  const [draft, setDraft] = useState<string>("");
  const [activeLayer, setActiveLayer] = useState<
    "direct_fix" | "native_rewrite" | "c1_upgrade"
  >("c1_upgrade");
  const [result, setResult] = useState<WritingEvaluation | null>(null);
  const [savedKeys, setSavedKeys] = useState<string[]>([]);
  const [isEvaluating, setIsEvaluating] = useState<boolean>(false);

  const activePrompt = PROMPTS_BY_BAND[selectedPromptIdx]!;

  const usedConnectors = useMemo(() => {
    const low = draft.toLowerCase();
    return SUGGESTED_CONNECTORS.filter((c) => low.includes(c));
  }, [draft]);

  const wordCount = useMemo(() => {
    const trimmed = draft.trim();
    return trimmed ? trimmed.split(/\s+/).length : 0;
  }, [draft]);

  const handleEvaluate = async () => {
    if (draft.trim().length < 10 || isEvaluating) {
      return;
    }
    setIsEvaluating(true);
    const token = getStoredToken();

    try {
      if (token) {
        const res = await evaluateWritingSubmission(
          {
            prompt_text: activePrompt.prompt,
            original_text: draft,
          },
          token,
        );
        setResult(res.evaluation);
        return;
      }

      // Offline preview 3-layer demonstration
      setResult({
        direct_fix: draft.trim().replace(/\bdepend of\b/gi, "depend on"),
        native_rewrite:
          "While the vendor's speed is impressive, our rollout hinges on passing a two-week security pilot first.",
        c1_upgrade:
          "Velocity advantages notwithstanding, full deployment remains predicated on validating compliance via a staged security pilot.",
        rubric: {
          cohesion: 86,
          lexical_richness: 82,
          grammatical_accuracy: 84,
          naturalness: 88,
        },
        coach_summary_es:
          "Estructura sólida y clara.\nElevamos el registro a C1 mediante 'notwithstanding' y 'predicated on'.",
        detected_errors: [],
        high_value_expressions: [
          {
            lexeme: "predicated on",
            context_example_en:
              "Full deployment remains predicated on validating compliance.",
            meaning_es: "sustentado en la premisa de",
          },
          {
            lexeme: "hinge on",
            context_example_en: "Our rollout hinges on passing a security pilot.",
            meaning_es: "depender crucialmente de",
          },
        ],
      });
    } finally {
      setIsEvaluating(false);
    }
  };

  const handleSavePhrase = async (
    lexeme: string,
    contextEn: string,
    meaningEs: string,
  ) => {
    const token = getStoredToken();
    if (token) {
      try {
        await savePhraseToSrs(
          {
            lexeme,
            context_example_en: contextEn,
            meaning_es: meaningEs,
          },
          token,
        );
      } catch {
        // Optimistic UI confirmation
      }
    }
    setSavedKeys((prev) => (prev.includes(lexeme) ? prev : [...prev, lexeme]));
  };

  return (
    <div className="min-h-dvh bg-obsidian-900 text-slate-100 flex flex-col">
      <header className="sticky top-0 z-30 bg-obsidian-950/95 backdrop-blur-md border-b border-obsidian-800 pt-safe pl-safe pr-safe">
        <div className="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between gap-3">
          <Link
            href="/"
            className="min-h-[40px] px-3 rounded-xl bg-obsidian-850 border border-obsidian-700 text-xs text-slate-300 flex items-center gap-1.5"
          >
            <ArrowLeft className="w-4 h-4" />
            <span>Tablero</span>
          </Link>

          <div className="flex items-center gap-2 text-xs font-semibold text-white">
            <PenTool className="w-4 h-4 text-fluent-emerald" />
            <span>Estudio de Escritura Progresiva · 3 Capas C1/C2</span>
          </div>

          <span className="text-xs font-mono text-slate-400">
            {wordCount} palabras
          </span>
        </div>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 md:px-6 py-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Pane: Prompt + Clean Editor + Connector Tracker */}
        <section className="lg:col-span-6 space-y-4">
          <div className="rounded-3xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs uppercase tracking-wider text-fluent-emerald font-semibold">
                Consigna Calibrada
              </span>
              <div className="flex gap-1.5">
                {PROMPTS_BY_BAND.map((p, idx) => (
                  <button
                    key={p.band}
                    type="button"
                    onClick={() => setSelectedPromptIdx(idx)}
                    className={`px-2.5 py-1 rounded-lg text-xs font-semibold ${
                      selectedPromptIdx === idx
                        ? "bg-fluent-indigo text-white"
                        : "bg-obsidian-900 text-slate-400 border border-obsidian-800"
                    }`}
                  >
                    {p.band}
                  </button>
                ))}
              </div>
            </div>

            <p className="text-sm text-slate-200 leading-relaxed bg-obsidian-900 border border-obsidian-800 rounded-2xl p-4">
              {activePrompt.prompt}
            </p>

            {/* Suggested Connectors Live Detector */}
            <div className="space-y-1.5">
              <div className="flex justify-between text-xs text-slate-400">
                <span>Conectores de cohesión sugeridos (toca para insertar)</span>
                <span className="font-mono text-fluent-emerald">
                  {usedConnectors.length}/{SUGGESTED_CONNECTORS.length} activos
                </span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {SUGGESTED_CONNECTORS.map((conn) => {
                  const used = usedConnectors.includes(conn);
                  return (
                    <button
                      key={conn}
                      type="button"
                      onClick={() =>
                        setDraft((prev) =>
                          prev ? `${prev.trim()} ${conn} ` : `${conn} `,
                        )
                      }
                      className={`px-2.5 py-1 rounded-lg text-xs border transition ${
                        used
                          ? "bg-fluent-emerald/20 border-fluent-emerald text-fluent-emerald font-semibold"
                          : "bg-obsidian-900 border-obsidian-700 text-slate-300 hover:border-slate-500"
                      }`}
                    >
                      {used ? `✓ ${conn}` : `+ ${conn}`}
                    </button>
                  );
                })}
              </div>
            </div>

            <textarea
              rows={8}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
                  e.preventDefault();
                  void handleEvaluate();
                }
              }}
              placeholder="Redacta aquí tu propuesta o correo en inglés... (Cmd/Ctrl + Enter para evaluar en 3 capas)"
              className="w-full p-4 rounded-2xl bg-obsidian-900 border border-obsidian-700 text-base text-white leading-relaxed focus:outline-none focus:border-fluent-emerald"
            />

            <button
              type="button"
              disabled={draft.trim().length < 10 || isEvaluating}
              onClick={() => void handleEvaluate()}
              className="w-full min-h-[52px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-sm flex items-center justify-center gap-2 disabled:opacity-40 shadow-lg shadow-fluent-emerald/20"
            >
              <Sparkles className="w-4 h-4" />
              <span>
                {isEvaluating
                  ? "Analizando con Editor Ejecutivo..."
                  : "Evaluar en 3 Capas (Direct · Native · C1 Upgrade)"}
              </span>
            </button>
          </div>
        </section>

        {/* Right Pane: 3-Layer Interactive Comparison + Rubric + 1-Click FSRS Save */}
        <section className="lg:col-span-6 space-y-4">
          {!result ? (
            <div className="rounded-3xl bg-obsidian-850 border border-obsidian-700 p-7 text-center space-y-3">
              <p className="text-sm font-semibold text-white">
                Comparador Estilístico de 3 Capas
              </p>
              <p className="text-xs text-slate-400 max-w-md mx-auto leading-relaxed">
                Al enviar tu texto recibirás simultáneamente tu corrección
                mínima (<strong>Direct Fix</strong>), la versión natural sin
                calcos (<strong>Native Rewrite</strong>) y la elevación
                ejecutiva (<strong>C1 Upgrade</strong>) con rúbrica analítica.
              </p>
            </div>
          ) : (
            <div className="rounded-3xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-5">
              {/* Layer Tabs */}
              <div className="grid grid-cols-3 gap-2 bg-obsidian-950 p-1.5 rounded-2xl border border-obsidian-800">
                {(
                  [
                    { id: "direct_fix", label: "1. Direct Fix" },
                    { id: "native_rewrite", label: "2. Native Rewrite" },
                    { id: "c1_upgrade", label: "3. C1 Upgrade" },
                  ] as const
                ).map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setActiveLayer(tab.id)}
                    className={`py-2.5 px-2 rounded-xl text-xs font-bold transition ${
                      activeLayer === tab.id
                        ? "bg-fluent-emerald text-obsidian-950"
                        : "text-slate-400 hover:text-white"
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>

              {/* Active Layer Text */}
              <div className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-4 space-y-2">
                <p className="text-sm sm:text-base text-white leading-relaxed">
                  {result[activeLayer]}
                </p>
                <p className="text-xs text-slate-400 whitespace-pre-line pt-1 border-t border-obsidian-800">
                  {result.coach_summary_es}
                </p>
              </div>

              {/* 4-Metric Rubric */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-center text-xs">
                {[
                  { label: "Cohesión", val: result.rubric.cohesion },
                  { label: "Riqueza Léxica", val: result.rubric.lexical_richness },
                  { label: "Gramática", val: result.rubric.grammatical_accuracy },
                  { label: "Naturalidad", val: result.rubric.naturalness },
                ].map((m) => (
                  <div
                    key={m.label}
                    className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-3"
                  >
                    <span className="text-slate-400 block">{m.label}</span>
                    <span className="text-lg font-bold text-fluent-emerald">
                      {m.val}
                    </span>
                  </div>
                ))}
              </div>

              {/* 1-Click Save High-Value Phrases to FSRS */}
              {result.high_value_expressions.length > 0 && (
                <div className="space-y-2">
                  <p className="text-xs font-semibold text-slate-300">
                    Frases recomendadas (toca para guardarlas en tu repaso):
                  </p>
                  {result.high_value_expressions.map((expr) => {
                    const isSaved = savedKeys.includes(expr.lexeme);
                    return (
                      <div
                        key={expr.lexeme}
                        className="rounded-2xl bg-obsidian-900 border border-obsidian-800 p-3.5 flex items-center justify-between gap-3"
                      >
                        <div className="text-xs space-y-0.5">
                          <p className="font-bold text-indigo-300">
                            {expr.lexeme}{" "}
                            <span className="font-normal text-slate-400">
                              — {expr.meaning_es}
                            </span>
                          </p>
                          <p className="text-slate-300">
                            “{expr.context_example_en}”
                          </p>
                        </div>

                        <button
                          type="button"
                          disabled={isSaved}
                          onClick={() =>
                            void handleSavePhrase(
                              expr.lexeme,
                              expr.context_example_en,
                              expr.meaning_es,
                            )
                          }
                          className={`shrink-0 min-h-[40px] px-3 rounded-xl text-xs font-semibold flex items-center gap-1.5 ${
                            isSaved
                              ? "bg-fluent-emerald/20 text-fluent-emerald border border-fluent-emerald/40"
                              : "bg-obsidian-800 hover:bg-obsidian-700 text-white border border-obsidian-700"
                          }`}
                        >
                          {isSaved ? (
                            <>
                              <Check className="w-3.5 h-3.5" />
                              <span>Guardada</span>
                            </>
                          ) : (
                            <>
                              <BookmarkPlus className="w-3.5 h-3.5" />
                              <span>Guardar frase</span>
                            </>
                          )}
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
