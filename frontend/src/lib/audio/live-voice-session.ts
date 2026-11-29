/**
 * Live Bidirectional Voice Session Controller (`WebAudio 16kHz Uplink` <-> `WS /api/v1/live/ws` <-> `24kHz Jitter Buffer`).
 * Production hardened:
 * - Supports `NEXT_PUBLIC_WS_URL` + `NEXT_PUBLIC_API_URL` + same-origin proxy.
 * - Replies `{"type": "pong"}` to 20s Cloud Run heartbeats.
 * - Resiliently reconnects WebSocket & resumes AudioContext on Wi-Fi -> 5G handoff or sleep wake.
 */

import { PcmJitterPlayer } from "@/lib/audio/pcm-jitter-player";

export type ConversationalMode =
  | "roleplay_mission"
  | "shadow_fluency"
  | "pronunciation_coach";

export interface SilentFeedbackCardEvent {
  raw_spoken: string;
  native_correction: string;
  grammar_tag: string;
  brief_tip_es: string;
  occurrences: number;
}

export interface LiveVoiceCallbacks {
  onReady?: (meta: {
    scenario_title: string;
    missions_es: string[];
    pending_lexemes: string[];
    cefr_level: string;
  }) => void;
  onSilentFeedbackCard?: (card: SilentFeedbackCardEvent) => void;
  onMissionCompleted?: (objectiveIndex: number, allCompleted: number[]) => void;
  onLexemeVerified?: (lexeme: string) => void;
  onTutorTranscript?: (text: string) => void;
  onMicLevel?: (rms: number) => void;
  onConnectionChange?: (connected: boolean) => void;
  onSessionClosedReason?: (reason: string) => void;
}

const WS_EXPLICIT_URL =
  process.env.NEXT_PUBLIC_WS_URL?.replace(/\/$/, "") ?? "";
const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "";

function buildLiveWsUrl(
  token: string,
  mode: ConversationalMode,
  nodeSlug?: string,
): string {
  const base =
    WS_EXPLICIT_URL ||
    (API_BASE_URL
      ? API_BASE_URL.replace(/^http/, "ws")
      : typeof window !== "undefined"
        ? window.location.origin.replace(/^http/, "ws")
        : "ws://localhost:8000");

  const params = new URLSearchParams({ token, mode });
  if (nodeSlug) {
    params.set("node_slug", nodeSlug);
  }
  return `${base}/api/v1/live/ws?${params.toString()}`;
}

export class LiveVoiceSession {
  private audioCtx: AudioContext | null = null;
  private jitterPlayer: PcmJitterPlayer | null = null;
  private mediaStream: MediaStream | null = null;
  private workletNode: AudioWorkletNode | null = null;
  private ws: WebSocket | null = null;
  private wakeLock: { release: () => Promise<void> } | null = null;
  private muted = false;
  private manuallyStopped = false;
  private consecutiveVoiceFrames = 0;
  private reconnectAttempts = 0;
  private reconnectTimer: number | null = null;
  private cleanupNetworkListeners: (() => void) | null = null;

  private activeOptions: {
    token: string;
    mode: ConversationalMode;
    nodeSlug?: string;
    callbacks: LiveVoiceCallbacks;
  } | null = null;

  /**
   * Must be invoked synchronously inside a user tap/click handler for Safari iOS standalone!
   */
  public async start(options: {
    token: string;
    mode: ConversationalMode;
    nodeSlug?: string;
    callbacks: LiveVoiceCallbacks;
    enableMic?: boolean;
  }): Promise<void> {
    this.manuallyStopped = false;
    this.reconnectAttempts = 0;
    this.activeOptions = options;

    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext?: typeof AudioContext })
        .webkitAudioContext;

    if (!AudioCtx) {
      throw new Error("Web Audio API no disponible en este navegador.");
    }

    this.audioCtx = new AudioCtx();
    if (this.audioCtx.state !== "running") {
      await this.audioCtx.resume();
    }
    this.jitterPlayer = new PcmJitterPlayer(this.audioCtx, 24000, 0.07);

    try {
      const navWithWake = navigator as Navigator & {
        wakeLock?: {
          request: (t: "screen") => Promise<{ release: () => Promise<void> }>;
        };
      };
      if (navWithWake.wakeLock) {
        this.wakeLock = await navWithWake.wakeLock.request("screen");
      }
    } catch {
      // Non-fatal
    }

    if (options.enableMic !== false && navigator.mediaDevices?.getUserMedia) {
      try {
        this.mediaStream = await navigator.mediaDevices.getUserMedia({
          audio: {
            channelCount: 1,
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        });
        await this.audioCtx.audioWorklet.addModule(
          "/worklets/pcm16-processor.js",
        );
        const source = this.audioCtx.createMediaStreamSource(this.mediaStream);
        this.workletNode = new AudioWorkletNode(
          this.audioCtx,
          "pcm16-capture-processor",
        );

        this.workletNode.port.onmessage = (
          ev: MessageEvent<{ pcm: ArrayBuffer; rms: number }>,
        ) => {
          const { pcm, rms } = ev.data;
          options.callbacks.onMicLevel?.(this.muted ? 0 : rms);

          if (!this.muted && rms > 0.045) {
            this.consecutiveVoiceFrames += 1;
            if (
              this.consecutiveVoiceFrames >= 3 &&
              this.jitterPlayer?.isPlaying
            ) {
              this.jitterPlayer.bargeInFlush();
            }
          } else {
            this.consecutiveVoiceFrames = 0;
          }

          if (
            !this.muted &&
            this.ws &&
            this.ws.readyState === WebSocket.OPEN
          ) {
            this.ws.send(pcm);
          }
        };

        source.connect(this.workletNode);
      } catch {
        // Fallback if mic unavailable
      }
    }

    this.bindNetworkAndVisibilityRecovery();
    this.openSocket();
  }

  private openSocket(): void {
    if (this.manuallyStopped || !this.activeOptions) {
      return;
    }

    const { token, mode, nodeSlug, callbacks } = this.activeOptions;
    const wsUrl = buildLiveWsUrl(token, mode, nodeSlug);
    const socket = new WebSocket(wsUrl);
    this.ws = socket;

    socket.onopen = () => {
      this.reconnectAttempts = 0;
      callbacks.onConnectionChange?.(true);
    };

    socket.onmessage = (event: MessageEvent<string>) => {
      try {
        const msg = JSON.parse(event.data) as Record<string, unknown>;
        const type = String(msg.type ?? "");

        if (type === "ping") {
          if (socket.readyState === WebSocket.OPEN) {
            socket.send(JSON.stringify({ type: "pong" }));
          }
          return;
        }

        if (type === "session_closed") {
          const reason = String(msg.reason ?? "budget_limit");
          this.manuallyStopped = true;
          callbacks.onSessionClosedReason?.(reason);
          void this.stop();
          return;
        }

        if (type === "session_ready") {
          callbacks.onReady?.({
            scenario_title: String(msg.scenario_title ?? "Live English Session"),
            missions_es: Array.isArray(msg.missions_es)
              ? (msg.missions_es as string[])
              : [],
            pending_lexemes: Array.isArray(msg.pending_lexemes)
              ? (msg.pending_lexemes as string[])
              : [],
            cefr_level: String(msg.cefr_level ?? "B2"),
          });
        } else if (type === "audio_pcm24" && typeof msg.data_b64 === "string") {
          this.jitterPlayer?.enqueueBase64Pcm16(msg.data_b64);
        } else if (type === "barge_in_interrupted") {
          this.jitterPlayer?.bargeInFlush();
        } else if (type === "silent_feedback_card") {
          callbacks.onSilentFeedbackCard?.({
            raw_spoken: String(msg.raw_spoken ?? ""),
            native_correction: String(msg.native_correction ?? ""),
            grammar_tag: String(msg.grammar_tag ?? ""),
            brief_tip_es: String(msg.brief_tip_es ?? ""),
            occurrences: Number(msg.occurrences ?? 1),
          });
        } else if (type === "mission_completed") {
          callbacks.onMissionCompleted?.(
            Number(msg.objective_index ?? 0),
            Array.isArray(msg.completed_indices)
              ? (msg.completed_indices as number[])
              : [Number(msg.objective_index ?? 0)],
          );
        } else if (
          type === "lexeme_spoken_verified" &&
          typeof msg.lexeme === "string"
        ) {
          callbacks.onLexemeVerified?.(msg.lexeme);
        } else if (
          type === "tutor_transcript" &&
          typeof msg.text === "string"
        ) {
          callbacks.onTutorTranscript?.(msg.text);
        }
      } catch {
        // Ignore malformed frames
      }
    };

    socket.onclose = (ev: CloseEvent) => {
      callbacks.onConnectionChange?.(false);
      // Do not auto-reconnect on intentional close (1000) or auth/policy rejection (1008)
      if (this.manuallyStopped || ev.code === 1000 || ev.code === 1008) {
        return;
      }
      this.scheduleReconnect();
    };
  }

  private scheduleReconnect(): void {
    if (this.manuallyStopped || this.reconnectAttempts >= 4) {
      return;
    }
    this.reconnectAttempts += 1;
    const delayMs = Math.min(8000, 1000 * 2 ** (this.reconnectAttempts - 1));
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
    }
    this.reconnectTimer = window.setTimeout(() => {
      if (this.audioCtx && this.audioCtx.state !== "running") {
        void this.audioCtx.resume().catch(() => {});
      }
      this.openSocket();
    }, delayMs);
  }

  private bindNetworkAndVisibilityRecovery(): void {
    const onOnline = () => {
      if (this.manuallyStopped) {
        return;
      }
      if (!this.ws || this.ws.readyState === WebSocket.CLOSED) {
        this.reconnectAttempts = 0;
        this.openSocket();
      }
    };

    const onVisibilityChange = () => {
      if (document.visibilityState === "visible" && !this.manuallyStopped) {
        if (this.audioCtx && this.audioCtx.state !== "running") {
          void this.audioCtx.resume().catch(() => {});
        }
        if (!this.ws || this.ws.readyState === WebSocket.CLOSED) {
          this.reconnectAttempts = 0;
          this.openSocket();
        }
      }
    };

    window.addEventListener("online", onOnline);
    document.addEventListener("visibilitychange", onVisibilityChange);
    this.cleanupNetworkListeners = () => {
      window.removeEventListener("online", onOnline);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }

  public sendTextUtterance(text: string): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN && text.trim()) {
      this.jitterPlayer?.bargeInFlush();
      this.ws.send(JSON.stringify({ type: "user_text", text: text.trim() }));
    }
  }

  public setMuted(mute: boolean): void {
    this.muted = mute;
  }

  public async stop(): Promise<void> {
    this.manuallyStopped = true;
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    this.cleanupNetworkListeners?.();
    this.cleanupNetworkListeners = null;

    this.jitterPlayer?.bargeInFlush();
    if (this.ws) {
      try {
        this.ws.close(1000, "Session ended by learner");
      } catch {
        // Ignore
      }
      this.ws = null;
    }
    if (this.workletNode) {
      this.workletNode.disconnect();
      this.workletNode = null;
    }
    if (this.mediaStream) {
      for (const track of this.mediaStream.getTracks()) {
        track.stop();
      }
      this.mediaStream = null;
    }
    if (this.audioCtx) {
      try {
        await this.audioCtx.close();
      } catch {
        // Ignore
      }
      this.audioCtx = null;
    }
    if (this.wakeLock) {
      try {
        await this.wakeLock.release();
      } catch {
        // Ignore
      }
      this.wakeLock = null;
    }
  }
}
