"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Check,
  Copy,
  Layers,
  Sparkles,
  UploadCloud,
} from "lucide-react";
import { getStoredToken } from "@/lib/api/client";
import {
  exportUltraBridgePrompt,
  importUltraBridgeReport,
} from "@/lib/api/phase3";
import type { ImportReportResponse } from "@/types/api";

const PREVIEW_MEGA_PROMPT = `# LEFT Fluent — Sesión Extendida en Gemini Ultra ($0 API Bridge)
Actúa como Tutor Ejecutivo de Inglés de LEFT Fluent (Nivel B2 -> C1).
1. Vectores actuales: Listening 640 | Speaking 475 | Writing 690 | Grammar 620 | Lexical 595
2. Expresiones FSRS a provocar: having said that, while I see the merit in, trade-off, account for
3. Errores a vigilar: depend_on_preposition ('depend on'), present_perfect_duration
Al decir 'CERRAR SESIÓN LEFT FLUENT', devuelve exclusivamente el bloque JSON LEFT_FLUENT_ULTRA_REPORT_V1.`;

export default function GeminiUltraBridgePage() {
  const [megaPrompt, setMegaPrompt] = useState<string>(PREVIEW_MEGA_PROMPT);
  const [copied, setCopied] = useState<boolean>(false);
  const [pastedReport, setPastedReport] = useState<string>("");
  const [importResult, setImportResult] =
    useState<ImportReportResponse | null>(null);
  const [isImporting, setIsImporting] = useState<boolean>(false);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      return;
    }
    void (async () => {
      try {
        const res = await exportUltraBridgePrompt(token);
        setMegaPrompt(res.mega_prompt);
      } catch {
        // Keep preview prompt
      }
    })();
  }, []);

  const handleCopyPrompt = async () => {
    await navigator.clipboard.writeText(megaPrompt);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2500);
  };

  const handleImport = async () => {
    if (pastedReport.trim().length < 5 || isImporting) {
      return;
    }
    setIsImporting(true);
    const token = getStoredToken();

    try {
      if (token) {
        const res = await importUltraBridgeReport(pastedReport, token);
        setImportResult(res);
        return;
      }

      // Offline preview import demonstration
      setImportResult({
        session_log_id: "00000000-0000-4000-8000-000000000099",
        report: {
          protocol: "LEFT_FLUENT_ULTRA_REPORT_V1",
          practice_minutes: 35,
          verified_spoken_lexemes: ["having said that", "trade-off"],
          verified_written_lexemes: ["albeit"],
          resolved_grammar_tags: ["depend_on_preposition"],
          fluency_rating_0_to_100: 88,
          summary_es:
            "35 minutos de negociación fluida importados a $0 costo API.",
        },
        verified_items_count: 3,
        resolved_errors_count: 1,
        before_vector: {
          speaking: 475,
          listening: 640,
          writing: 690,
          grammar: 620,
          lexical_range: 595,
        },
        after_vector: {
          speaking: 494,
          listening: 652,
          writing: 696,
          grammar: 629,
          lexical_range: 607,
          cefr_level: "B2",
          weekly_history: [],
          updated_at: new Date().toISOString(),
        },
      });
    } finally {
      setIsImporting(false);
    }
  };

  return (
    <div className="min-h-dvh bg-obsidian-900 text-slate-100 flex flex-col">
      <header className="sticky top-0 z-30 bg-obsidian-950/95 backdrop-blur-md border-b border-obsidian-800 pt-safe pl-safe pr-safe">
        <div className="max-w-6xl mx-auto px-4 py-3 flex items-center justify-between gap-3">
          <Link
            href="/"
            className="min-h-[40px] px-3 rounded-xl bg-obsidian-850 border border-obsidian-700 text-xs text-slate-300 flex items-center gap-1.5"
          >
            <ArrowLeft className="w-4 h-4" />
            <span>Tablero</span>
          </Link>

          <div className="flex items-center gap-2 text-xs font-semibold text-white">
            <Layers className="w-4 h-4 text-fluent-emerald" />
            <span>Puente Gemini Ultra · $0 Costo API</span>
          </div>

          <span className="text-xs font-mono text-fluent-emerald">30–60 min</span>
        </div>
      </header>

      <main className="flex-1 max-w-6xl w-full mx-auto px-4 md:px-6 py-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Step 1: 1-Click Export Contextualized Mega-Prompt */}
        <section className="lg:col-span-6 rounded-3xl bg-obsidian-850 border border-obsidian-700 p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs uppercase tracking-wider text-fluent-emerald font-semibold">
                Paso 1 · Exportar Contexto FSRS + Error Ledger
              </p>
              <h2 className="text-lg font-bold text-white">
                Mega-Prompt Personalizado
              </h2>
            </div>
            <button
              type="button"
              onClick={() => void handleCopyPrompt()}
              className="min-h-[44px] px-4 rounded-xl bg-fluent-emerald text-obsidian-950 font-bold text-xs flex items-center gap-2 shadow-lg shadow-fluent-emerald/20"
            >
              {copied ? (
                <>
                  <Check className="w-4 h-4" />
                  <span>¡Copiado!</span>
                </>
              ) : (
                <>
                  <Copy className="w-4 h-4" />
                  <span>Copiar en 1 Clic</span>
                </>
              )}
            </button>
          </div>

          <pre className="rounded-2xl bg-obsidian-950 border border-obsidian-800 p-4 text-xs text-slate-300 whitespace-pre-wrap font-mono max-h-80 overflow-y-auto">
            {megaPrompt}
          </pre>
        </section>

        {/* Step 2: Paste Returned Report & Watch Level Bars Rise */}
        <section className="lg:col-span-6 rounded-3xl bg-obsidian-850 border border-obsidian-700 p-6 space-y-4">
          <div>
            <p className="text-xs uppercase tracking-wider text-indigo-300 font-semibold">
              Paso 2 · Sincronizar Regreso
            </p>
            <h2 className="text-lg font-bold text-white">
              Importar Resumen de Gemini Ultra
            </h2>
          </div>

          <textarea
            rows={7}
            value={pastedReport}
            onChange={(e) => setPastedReport(e.target.value)}
            placeholder='Pega aquí el bloque JSON generado al cerrar tu sesión en Gemini Ultra (o tus notas libres de práctica)...'
            className="w-full p-4 rounded-2xl bg-obsidian-900 border border-obsidian-700 text-sm font-mono text-white focus:outline-none focus:border-fluent-emerald"
          />

          <button
            type="button"
            disabled={pastedReport.trim().length < 5 || isImporting}
            onClick={() => void handleImport()}
            className="w-full min-h-[50px] rounded-2xl bg-fluent-indigo hover:bg-indigo-500 text-white font-bold text-sm flex items-center justify-center gap-2 disabled:opacity-40"
          >
            <UploadCloud className="w-4 h-4" />
            <span>
              {isImporting
                ? "Validando Logros..."
                : "Sincronizar Progreso en mis 5 Vectores"}
            </span>
          </button>

          {importResult && (
            <div className="rounded-2xl bg-obsidian-900 border border-fluent-emerald/40 p-4 space-y-3">
              <div className="flex items-center gap-2 text-xs font-bold text-fluent-emerald">
                <Sparkles className="w-4 h-4" />
                <span>{importResult.report.summary_es}</span>
              </div>

              {(
                [
                  "speaking",
                  "listening",
                  "writing",
                  "grammar",
                  "lexical_range",
                ] as const
              ).map((axis) => {
                const before = Number(importResult.before_vector[axis] ?? 0);
                const after = importResult.after_vector[axis];
                const gain = after - before;
                return (
                  <div key={axis} className="space-y-1 text-xs">
                    <div className="flex justify-between">
                      <span className="capitalize text-slate-300">{axis}</span>
                      <span className="font-mono text-fluent-emerald">
                        {before} → {after} ({gain >= 0 ? `+${gain}` : gain})
                      </span>
                    </div>
                    <div className="h-2 rounded-full bg-obsidian-950 overflow-hidden">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-fluent-indigo to-fluent-emerald transition-all duration-500"
                        style={{ width: `${Math.min(100, after / 10)}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
