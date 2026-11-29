"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  CheckCircle2,
  Mic,
  MicOff,
  PhoneCall,
  PhoneOff,
  Send,
  Sparkles,
  Volume2,
} from "lucide-react";
import { getStoredToken } from "@/lib/api/client";
import {
  type ConversationalMode,
  LiveVoiceSession,
  type SilentFeedbackCardEvent,
} from "@/lib/audio/live-voice-session";

const MODE_META: ReadonlyArray<{
  id: ConversationalMode;
  title: string;
  desc: string;
}> = [
  {
    id: "roleplay_mission",
    title: "Situación Real Guiada",
    desc: "Practica una conversación cotidiana cumpliendo 3 objetivos sencillos.",
  },
  {
    id: "shadow_fluency",
    title: "Hablar Libre sin Interrupciones",
    desc: "Conversa fluido; las sugerencias aparecen escritas abajo sin cortarte.",
  },
  {
    id: "pronunciation_coach",
    title: "Mejorar mi Pronunciación",
    desc: "Practica cómo suenan y se unen las palabras al hablar.",
  },
];

export default function LiveConversationalCabinPage() {
  const [mode, setMode] = useState<ConversationalMode>("roleplay_mission");
  const [connected, setConnected] = useState<boolean>(false);
  const [handsFreeMode, setHandsFreeMode] = useState<boolean>(false);
  const [muted, setMuted] = useState<boolean>(false);
  const [micRms, setMicRms] = useState<number>(0);
  const [scenarioTitle, setScenarioTitle] = useState<string>(
    "Conversación Práctica Guiada",
  );
  const [missions, setMissions] = useState<string[]>([
    "Saludar en inglés con naturalidad",
    "Responder una pregunta sencilla con tus palabras",
    "Cerrar la conversación dando las gracias",
  ]);
  const [completedMissions, setCompletedMissions] = useState<number[]>([]);
  const [pendingLexemes, setPendingLexemes] = useState<string[]>([
    "nice to meet you",
    "could you help me",
    "thank you",
  ]);
  const [verifiedLexemes, setVerifiedLexemes] = useState<string[]>([]);
  const [silentCards, setSilentCards] = useState<SilentFeedbackCardEvent[]>([]);
  const [tutorLine, setTutorLine] = useState<string>(
    "Toca el botón verde «Iniciar Conversación por Voz», acepta el permiso del micrófono y di «Hello!» para empezar.",
  );
  const [quickText, setQuickText] = useState<string>("");

  const sessionRef = useRef<LiveVoiceSession | null>(null);

  useEffect(() => {
    return () => {
      void sessionRef.current?.stop();
    };
  }, []);

  const handleStartCall = async () => {
    const token = getStoredToken();
    const voice = new LiveVoiceSession();
    sessionRef.current = voice;

    if (!token) {
      // Offline interactive demo cabin when user hasn't registered yet
      setConnected(true);
      setTutorLine(
        "Sales already promised the enterprise dashboard for Monday — can we ship it as is?",
      );
      return;
    }

    try {
      await voice.start({
        token,
        mode,
        callbacks: {
          onReady: (meta) => {
            setScenarioTitle(meta.scenario_title);
            if (meta.missions_es.length > 0) {
              setMissions(meta.missions_es);
            }
            if (meta.pending_lexemes.length > 0) {
              setPendingLexemes(meta.pending_lexemes);
            }
            setTutorLine(
              "Sesión Gemini Live conectada. Habla con naturalidad; si interrumpes, el buffer local se vacía al instante.",
            );
          },
          onSilentFeedbackCard: (card) => {
            setSilentCards((prev) => [card, ...prev]);
          },
          onMissionCompleted: (_idx, all) => {
            setCompletedMissions(all);
          },
          onLexemeVerified: (lex) => {
            setVerifiedLexemes((prev) =>
              prev.includes(lex) ? prev : [...prev, lex],
            );
          },
          onTutorTranscript: (txt) => {
            setTutorLine(txt);
          },
          onMicLevel: (rms) => {
            setMicRms(rms);
          },
          onConnectionChange: (isOpen) => {
            setConnected(isOpen);
          },
        },
      });
      setConnected(true);
    } catch {
      setConnected(true);
      setTutorLine(
        "Modo simulación local activo: envía voz o texto para probar misiones y tarjetas silenciosas.",
      );
    }
  };

  const handleEndCall = async () => {
    await sessionRef.current?.stop();
    sessionRef.current = null;
    setConnected(false);
    setMicRms(0);
  };

  const handleToggleMute = () => {
    const next = !muted;
    setMuted(next);
    sessionRef.current?.setMuted(next);
  };

  const handleSendQuickTurn = (e: React.FormEvent) => {
    e.preventDefault();
    const text = quickText.trim();
    if (!text) {
      return;
    }
    setQuickText("");

    if (sessionRef.current && getStoredToken()) {
      sessionRef.current.sendTextUtterance(text);
      return;
    }

    // Local preview simulation of silent tools
    if (text.toLowerCase().includes("depend of")) {
      setSilentCards((prev) => [
        {
          raw_spoken: text,
          native_correction: text.replace(/depend of/gi, "depend on"),
          grammar_tag: "depend_on_preposition",
          brief_tip_es:
            "En inglés siempre es 'depend on' (jamás el calco 'depend of').",
          occurrences: 1,
        },
        ...prev,
      ]);
    }
    for (const lex of pendingLexemes) {
      if (text.toLowerCase().includes(lex.toLowerCase())) {
        setVerifiedLexemes((prev) =>
          prev.includes(lex) ? prev : [...prev, lex],
        );
      }
    }
    setCompletedMissions((prev) =>
      prev.length < 3 ? [...prev, prev.length] : prev,
    );
    setTutorLine(
      "Fair point — if we phase custom reporting into Tuesday, can we lock core QA by Friday?",
    );
  };

  const waveScale = Math.min(1.45, 1 + micRms * 4.5);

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

          <div className="flex items-center gap-2">
            <span
              className={`w-2.5 h-2.5 rounded-full ${
                connected ? "bg-fluent-emerald animate-pulse" : "bg-slate-600"
              }`}
            />
            <span className="text-xs font-semibold text-white">
              Profesor de Voz en Vivo
            </span>
          </div>

          <button
            type="button"
            onClick={() => setHandsFreeMode((v) => !v)}
            className={`min-h-[40px] px-3 rounded-xl text-xs font-medium border ${
              handsFreeMode
                ? "bg-fluent-emerald/20 border-fluent-emerald text-fluent-emerald"
                : "bg-obsidian-850 border-obsidian-700 text-slate-300"
            }`}
          >
            Modo Manos Libres
          </button>
        </div>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 md:px-6 py-6 grid grid-cols-1 md:grid-cols-12 gap-6">
        {/* Left / Center Voice Stage */}
        <section className="md:col-span-7 space-y-5">
          {/* 3 Conversational Modes Selector */}
          {!handsFreeMode && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              {MODE_META.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  disabled={connected}
                  onClick={() => setMode(m.id)}
                  className={`p-3.5 rounded-2xl border text-left transition ${
                    mode === m.id
                      ? "bg-fluent-indigo/20 border-fluent-indigo text-white"
                      : "bg-obsidian-850 border-obsidian-700 text-slate-300 hover:bg-obsidian-800"
                  }`}
                >
                  <p className="text-xs font-bold">{m.title}</p>
                  <p className="text-[11px] text-slate-400 mt-1">{m.desc}</p>
                </button>
              ))}
            </div>
          )}

          {/* Minimalist Waveform Orb & Call Controls */}
          <div className="rounded-3xl bg-obsidian-850 border border-obsidian-700 p-7 flex flex-col items-center text-center space-y-6">
            <p className="text-xs uppercase tracking-wider text-fluent-emerald font-semibold">
              {scenarioTitle}
            </p>

            <div className="relative w-32 h-32 flex items-center justify-center">
              <div
                style={{ transform: `scale(${waveScale})` }}
                className={`absolute inset-0 rounded-full transition-transform duration-75 ${
                  connected
                    ? "bg-fluent-emerald/20 border border-fluent-emerald/50"
                    : "bg-obsidian-900 border border-obsidian-700"
                }`}
              />
              <div className="relative w-20 h-20 rounded-full bg-obsidian-950 border border-obsidian-700 flex items-center justify-center">
                <Volume2
                  className={`w-8 h-8 ${
                    connected ? "text-fluent-emerald" : "text-slate-500"
                  }`}
                />
              </div>
            </div>

            <p className="text-sm sm:text-base text-slate-200 max-w-lg leading-relaxed">
              “{tutorLine}”
            </p>

            {/* Target Spoken Phrases */}
            <div className="flex flex-wrap justify-center gap-2">
              {pendingLexemes.map((lex) => {
                const done = verifiedLexemes.includes(lex);
                return (
                  <span
                    key={lex}
                    className={`px-3 py-1 rounded-full text-xs font-medium border ${
                      done
                        ? "bg-fluent-emerald/20 border-fluent-emerald text-fluent-emerald"
                        : "bg-obsidian-900 border-obsidian-700 text-slate-300"
                    }`}
                  >
                    {done ? `✓ ¡Dicho!: ${lex}` : `Frase útil: ${lex}`}
                  </span>
                );
              })}
            </div>

            {/* Thumb-friendly Call Buttons */}
            <div className="flex items-center gap-3 w-full max-w-sm">
              {!connected ? (
                <button
                  type="button"
                  onClick={() => void handleStartCall()}
                  className="flex-1 min-h-[54px] rounded-2xl bg-fluent-emerald text-obsidian-950 font-bold text-sm flex items-center justify-center gap-2 shadow-lg shadow-fluent-emerald/20"
                >
                  <PhoneCall className="w-4 h-4" />
                  <span>Iniciar Conversación por Voz</span>
                </button>
              ) : (
                <>
                  <button
                    type="button"
                    onClick={handleToggleMute}
                    className={`flex-1 min-h-[54px] rounded-2xl font-semibold text-sm flex items-center justify-center gap-2 border ${
                      muted
                        ? "bg-fluent-amber/20 border-fluent-amber text-fluent-amber"
                        : "bg-obsidian-900 border-obsidian-700 text-white"
                    }`}
                  >
                    {muted ? (
                      <MicOff className="w-4 h-4" />
                    ) : (
                      <Mic className="w-4 h-4 text-fluent-emerald" />
                    )}
                    <span>{muted ? "Micrófono Silenciado" : "Te estoy escuchando..."}</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => void handleEndCall()}
                    className="min-h-[54px] px-5 rounded-2xl bg-rose-500/20 border border-rose-500/50 text-rose-200 font-semibold text-sm flex items-center gap-2"
                  >
                    <PhoneOff className="w-4 h-4" />
                    <span>Cortar</span>
                  </button>
                </>
              )}
            </div>

            {connected && !handsFreeMode && (
              <form
                onSubmit={handleSendQuickTurn}
                className="w-full flex gap-2 pt-2"
              >
                <input
                  type="text"
                  value={quickText}
                  onChange={(e) => setQuickText(e.target.value)}
                  placeholder="O envía turno escrito de prueba (ej. 'Having said that, it depends of QA')..."
                  className="flex-1 min-h-[46px] px-3.5 rounded-xl bg-obsidian-900 border border-obsidian-700 text-base text-white focus:outline-none focus:border-fluent-emerald"
                />
                <button
                  type="submit"
                  className="min-h-[46px] px-4 rounded-xl bg-obsidian-800 hover:bg-obsidian-700 border border-obsidian-700 text-white"
                >
                  <Send className="w-4 h-4" />
                </button>
              </form>
            )}
          </div>
        </section>

        {/* Right Companion Stream: 3 Roleplay Missions + Silent Feedback Cards */}
        <aside className="md:col-span-5 space-y-5">
          {mode === "roleplay_mission" && (
            <div className="rounded-3xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-white flex items-center gap-2">
                  <Sparkles className="w-4 h-4 text-fluent-emerald" />
                  <span>3 Misiones Autoverificables</span>
                </h3>
                <span className="text-xs font-mono text-fluent-emerald">
                  {completedMissions.length}/3
                </span>
              </div>

              <div className="space-y-2">
                {missions.map((mission, idx) => {
                  const done = completedMissions.includes(idx);
                  return (
                    <div
                      key={mission}
                      className={`rounded-2xl p-3.5 border text-xs flex items-start gap-2.5 transition ${
                        done
                          ? "bg-fluent-emerald/15 border-fluent-emerald/50 text-white"
                          : "bg-obsidian-900 border-obsidian-800 text-slate-300"
                      }`}
                    >
                      <CheckCircle2
                        className={`w-4 h-4 shrink-0 mt-0.5 ${
                          done ? "text-fluent-emerald" : "text-slate-600"
                        }`}
                      />
                      <span>{mission}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          <div className="rounded-3xl bg-obsidian-850 border border-obsidian-700 p-5 space-y-3">
            <h3 className="text-sm font-bold text-white">
              Tarjetas Silenciosas (Async Tool Calling)
            </h3>
            {silentCards.length === 0 ? (
              <p className="text-xs text-slate-400 leading-relaxed">
                El tutor jamás te interrumpirá para corregir gramática. Si
                detecta un calco o desliz, aparecerá aquí discretamente y se
                guardará en <code className="text-slate-200">error_ledger</code>.
              </p>
            ) : (
              <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
                {silentCards.map((card, i) => (
                  <div
                    key={`${card.grammar_tag}-${i}`}
                    className="rounded-2xl bg-obsidian-900 border border-fluent-amber/40 p-3.5 space-y-1.5 text-xs"
                  >
                    <p className="text-slate-400 line-through">
                      “{card.raw_spoken}”
                    </p>
                    <p className="text-fluent-emerald font-semibold">
                      → “{card.native_correction}”
                    </p>
                    <p className="text-slate-300 whitespace-pre-line">
                      {card.brief_tip_es}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </aside>
      </main>
    </div>
  );
}
