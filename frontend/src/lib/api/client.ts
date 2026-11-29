import type {
  AuthTokenResponse,
  CEFRLevel,
  CurriculumExercise,
  CurriculumNode,
  DashboardResponse,
  NodeDetailResponse,
  NodeSummary,
  SessionMode,
  SessionPlanResponse,
  SubmitItemResponse,
} from "@/types/api";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "";

const TOKEN_STORAGE_KEY = "left_fluent_jwt_v1";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export const AUTH_CHANGE_EVENT = "left-fluent-auth-change";

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") {
    return;
  }
  if (token === null) {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  } else {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  }
  window.dispatchEvent(new Event(AUTH_CHANGE_EVENT));
}

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null,
): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Content-Type", "application/json");
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const errBody = (await response.json()) as { detail?: string };
      if (typeof errBody.detail === "string") {
        detail = errBody.detail;
      }
    } catch {
      // Keep HTTP status fallback
    }
    throw new Error(detail);
  }

  return (await response.json()) as T;
}

export async function fetchAccessPolicy(): Promise<{
  invite_code_required: boolean;
}> {
  return apiFetch<{ invite_code_required: boolean }>(
    "/api/v1/auth/access-policy",
    { method: "GET" },
  );
}

export async function quickAccessLogin(
  accessCode: string,
): Promise<AuthTokenResponse> {
  return apiFetch<AuthTokenResponse>("/api/v1/auth/quick-access", {
    method: "POST",
    body: JSON.stringify({ access_code: accessCode }),
  });
}

export async function registerAccount(input: {
  email: string;
  password: string;
  display_name: string;
  daily_goal_minutes?: number;
  invite_code?: string;
}): Promise<AuthTokenResponse> {
  return apiFetch<AuthTokenResponse>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function loginAccount(input: {
  email: string;
  password: string;
}): Promise<AuthTokenResponse> {
  return apiFetch<AuthTokenResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function fetchDashboard(token: string): Promise<DashboardResponse> {
  return apiFetch<DashboardResponse>("/api/v1/me/dashboard", { method: "GET" }, token);
}

export async function requestSessionPlan(
  targetMinutes: number,
  token: string,
): Promise<SessionPlanResponse> {
  return apiFetch<SessionPlanResponse>(
    "/api/v1/sessions/plan",
    {
      method: "POST",
      body: JSON.stringify({ target_minutes: targetMinutes }),
    },
    token,
  );
}

export async function fetchNodeSummaries(
  cefrLevel?: CEFRLevel,
): Promise<NodeSummary[]> {
  const query = cefrLevel ? `?cefr_level=${encodeURIComponent(cefrLevel)}` : "";
  return apiFetch<NodeSummary[]>(`/api/v1/practice/nodes${query}`);
}

export async function fetchPracticeNode(
  nodeIdOrSlug: string,
): Promise<NodeDetailResponse> {
  return apiFetch<NodeDetailResponse>(
    `/api/v1/practice/nodes/${encodeURIComponent(nodeIdOrSlug)}`,
  );
}

export async function submitPracticeItem(
  payload: {
    node_id: string;
    item_id: string;
    user_answer: string;
    response_time_ms?: number;
  },
  token: string,
): Promise<SubmitItemResponse> {
  return apiFetch<SubmitItemResponse>(
    "/api/v1/practice/submit-item",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    token,
  );
}

export async function completePracticeSession(
  payload: {
    session_type: SessionMode;
    duration_seconds: number;
    items_completed: number;
    correct_count: number;
    node_slug?: string | null;
  },
  token: string,
): Promise<{ session_log_id: string }> {
  return apiFetch<{ session_log_id: string }>(
    "/api/v1/practice/complete-session",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    token,
  );
}

export type AudioSpeed = "normal" | "slow";

let activeAudioElement: HTMLAudioElement | null = null;
let cloudTtsUnavailable = false;

export async function playTtsAudio(
  sha256Hash: string,
  fallbackText: string,
  speed: AudioSpeed = "normal",
): Promise<void> {
  if (typeof window === "undefined") {
    return;
  }

  if (activeAudioElement) {
    activeAudioElement.pause();
    activeAudioElement = null;
  }
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }

  const targetPlaybackRate = speed === "slow" ? 0.68 : 1.0;

  if (
    !cloudTtsUnavailable &&
    /^[0-9a-f]{64}$/i.test(sha256Hash) &&
    !/^0+$/.test(sha256Hash)
  ) {
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/tts/${sha256Hash}`);
      if (res.ok) {
        const blob = await res.blob();
        const objectUrl = URL.createObjectURL(blob);
        const audio = new Audio(objectUrl) as HTMLAudioElement & {
          preservesPitch?: boolean;
          webkitPreservesPitch?: boolean;
          mozPreservesPitch?: boolean;
        };
        audio.setAttribute("playsinline", "true");
        audio.preservesPitch = true;
        audio.webkitPreservesPitch = true;
        audio.mozPreservesPitch = true;
        audio.defaultPlaybackRate = targetPlaybackRate;
        audio.playbackRate = targetPlaybackRate;
        activeAudioElement = audio;
        audio.onended = () => {
          URL.revokeObjectURL(objectUrl);
          if (activeAudioElement === audio) {
            activeAudioElement = null;
          }
        };
        await audio.play();
        audio.playbackRate = targetPlaybackRate;
        return;
      }
      if (res.status === 503 || res.status === 403 || res.status === 500) {
        cloudTtsUnavailable = true;
      }
    } catch {
      // Graceful fallback to browser speech synthesis
    }
  }

  if ("speechSynthesis" in window) {
    const utterance = new SpeechSynthesisUtterance(fallbackText);
    utterance.lang = "en-US";
    utterance.rate = speed === "slow" ? 0.62 : 0.92;
    const voices = window.speechSynthesis.getVoices();
    const preferredVoice =
      voices.find(
        (v) =>
          v.lang === "en-US" &&
          /Samantha|Google US English|Natural/i.test(v.name),
      ) ??
      voices.find((v) => v.lang.startsWith("en-US")) ??
      voices.find((v) => v.lang.startsWith("en"));
    if (preferredVoice) {
      utterance.voice = preferredVoice;
    }
    window.speechSynthesis.speak(utterance);
  }
}

export function evaluateOfflineSubmission(
  exercise: CurriculumExercise,
  rawAnswer: string,
): boolean {
  const clean = (val: string) =>
    val
      .trim()
      .toLowerCase()
      .replace(/[’‘]/g, "'")
      .replace(/[.?!,;:"“”]+$/g, "")
      .replace(/\bshould've\b/g, "should have")
      .replace(/\bcould've\b/g, "could have")
      .replace(/\bi'm\b/g, "i am")
      .replace(/\bwe'll\b/g, "we will")
      .replace(/\s+/g, " ")
      .trim();

  const candidate = clean(rawAnswer);
  if (!candidate) {
    return false;
  }
  const pool = [exercise.canonical_answer, ...exercise.accepted_answers];
  return pool.some((ans) => clean(ans) === candidate);
}

export function buildPreviewPracticeNode(): CurriculumNode {
  return {
    node_slug: "b2-speaking-scope-negotiation-03",
    cefr_level: "B2",
    skill_focus: "speaking",
    order_index: 3,
    domain: "client_negotiation",
    title: "Negociación de alcance, plazos y contrapropuestas constructivas",
    summary_es:
      "Aprende a decir 'no' protegiendo la relación comercial: valida la prioridad del cliente,\nexpón el 'trade-off' real y ofrece una contrapropuesta accionable.",
    glossary: [
      {
        lexeme: "see where you're coming from",
        meaning_es: "entender tu postura / punto",
        example_en: "I see where you're coming from on the launch date.",
        tts_sha256:
          "0000000000000000000000000000000000000000000000000000000000000001",
      },
      {
        lexeme: "having said that",
        meaning_es: "dicho esto / ahora bien",
        example_en: "The upside is clear; having said that, bandwidth is tight.",
        tts_sha256:
          "0000000000000000000000000000000000000000000000000000000000000002",
      },
      {
        lexeme: "trade-off",
        meaning_es: "concesión mutua / equilibrio de prioridades",
        example_en: "Speed versus customization is the main trade-off here.",
        tts_sha256:
          "0000000000000000000000000000000000000000000000000000000000000003",
      },
      {
        lexeme: "sign off on",
        meaning_es: "dar el visto bueno formal",
        example_en: "Finance needs to sign off on any discount above 15%.",
        tts_sha256:
          "0000000000000000000000000000000000000000000000000000000000000004",
      },
    ],
    grammar_notes_es: [
      "Evita 'compromise' por 'compromiso' ('my commitment'); 'compromise' implica ceder a mitad de camino o poner en riesgo.",
      "Usa condicionales de intercambio ('If you commit to X, we can deliver Y') para proteger margen y alcance.",
    ],
    missions_es: [
      "Empatizar diciendo 'I see where you're coming from'",
      "Introducir capacidad real con 'Having said that...'",
      "Cerrar un intercambio condicional verificable",
    ],
    writing_prompt_en:
      "Write an 85-word negotiation email proposing a clear trade-off.",
    exercises: [
      {
        item_id: "b2_n3_ex1",
        exercise_type: "contextual_choice",
        prompt_es:
          "Cuidado con el falso amigo ejecutivo 'compromise' vs 'commitment':",
        prompt_en:
          "Delivering zero-downtime reliability is our core ___ to enterprise customers.",
        options: ["commitment", "compromise", "compromising", "promising"],
        correct_index: 0,
        canonical_answer: "commitment",
        accepted_answers: ["commitment"],
        target_lexeme: "commitment vs compromise",
        grammar_tag: "b2_false_friend_commitment_compromise",
        explanation_es:
          "'Commitment' = compromiso firme.\n'Compromise' significa ceder terreno o poner algo en riesgo ('compromise security').",
        tts_text:
          "Delivering zero-downtime reliability is our core commitment to enterprise customers.",
        tts_sha256:
          "0000000000000000000000000000000000000000000000000000000000000011",
      },
      {
        item_id: "b2_n3_ex2",
        exercise_type: "sentence_bridge",
        prompt_es:
          "Pivota con tacto desde el entusiasmo hacia la restricción operativa:",
        prompt_en:
          "Adding custom analytics would impress the board; [ ___ ] it would push launch into Q1.",
        clause_a: "Adding custom analytics would impress the board;",
        clause_b: "it would push our launch date into Q1.",
        options: ["having said that,", "because of", "in order to", "as long as"],
        correct_index: 0,
        canonical_answer: "having said that,",
        accepted_answers: ["having said that,"],
        target_lexeme: "having said that",
        grammar_tag: "b2_pivot_having_said_that",
        explanation_es:
          "'Having said that' ('dicho esto') es el puente ideal para introducir límites reales sin confrontar.",
        tts_text:
          "Adding custom analytics would impress the board; having said that, it would push our launch date into Q1.",
        tts_sha256:
          "0000000000000000000000000000000000000000000000000000000000000012",
      },
      {
        item_id: "b2_n3_ex3",
        exercise_type: "listening_cloze",
        prompt_es:
          "Escucha cómo piden aprobación formal y escribe la partícula faltante:",
        prompt_en:
          "Once legal signs ___ on the redlines, we can countersign today.",
        masked_sentence_en:
          "Once legal signs ___ on the redlines, we can countersign today.",
        canonical_answer: "off",
        accepted_answers: ["off"],
        target_lexeme: "sign off on",
        grammar_tag: "b2_phrasal_sign_off_on",
        explanation_es:
          "'Sign off on something' expresa dar visto bueno ejecutivo oficial antes de ejecutar.",
        tts_text:
          "Once legal signs off on the redlines, we can countersign today.",
        tts_sha256:
          "0000000000000000000000000000000000000000000000000000000000000013",
      },
      {
        item_id: "b2_n3_ex4",
        exercise_type: "guided_rewrite",
        prompt_es:
          "Transforma este rechazo plano en contrapropuesta condicional usando 'if we move to a two-year agreement':",
        prompt_en: "No, we can't include onboarding training for free.",
        source_sentence: "No, we can't include onboarding training for free.",
        canonical_answer:
          "We can include onboarding training if we move to a two-year agreement.",
        accepted_answers: [
          "We can include onboarding training if we move to a two-year agreement.",
          "We'd be happy to include onboarding training if we move to a two-year agreement.",
        ],
        target_lexeme: "conditional trade-off",
        grammar_tag: "b2_yes_if_negotiation_frame",
        explanation_es:
          "Cambia el 'No, we can't X' por un intercambio de valor: 'We can include X if we move to Y'.",
        tts_text:
          "We can include onboarding training if we move to a two-year agreement.",
        tts_sha256:
          "0000000000000000000000000000000000000000000000000000000000000014",
      },
      {
        item_id: "b2_n3_ex6",
        exercise_type: "active_recall_typing",
        prompt_es:
          "Producción activa: escribe el sustantivo en inglés para 'equilibrio / sacrificio entre dos prioridades':",
        prompt_en:
          "Every architecture decision involves a ___ between speed and flexibility.",
        canonical_answer: "trade-off",
        accepted_answers: ["trade-off", "tradeoff"],
        target_lexeme: "trade-off",
        grammar_tag: "b2_recall_trade_off",
        explanation_es:
          "'Trade-off' condensa con precisión ejecutiva qué sacrificas a cambio de ganar velocidad o margen.",
        tts_text:
          "Every architecture decision involves a trade-off between speed and flexibility.",
        tts_sha256:
          "0000000000000000000000000000000000000000000000000000000000000015",
      },
    ],
  };
}

export function buildPreviewDashboard(): DashboardResponse {
  return {
    user: {
      id: "00000000-0000-4000-8000-000000000001",
      email: "executive@left.corp",
      display_name: "Modo Vista Previa (LEFT Suite)",
      native_lang: "es",
      daily_goal_minutes: 10,
      created_at: new Date().toISOString(),
    },
    skill_vector: {
      listening: 640,
      speaking: 475,
      writing: 690,
      grammar: 620,
      lexical_range: 595,
      cefr_level: "B2",
      weekly_history: [],
      updated_at: new Date().toISOString(),
    },
    active_streak_days: 6,
    pending_errors_count: 3,
    needs_placement_test: true,
    triple_mastery: {
      total_items: 42,
      due_now_count: 5,
      fully_mastered_count: 19,
      pending_spoken_verification: 14,
      pending_written_verification: 9,
    },
  };
}

export function buildPreviewSessionPlan(targetMinutes: number): SessionPlanResponse {
  if (targetMinutes <= 2) {
    return {
      session_mode: "early_exit_1m",
      requested_minutes: 1,
      total_allocated_seconds: 60,
      cefr_target: "B2",
      weakest_skill_focus: "speaking",
      early_exit_1m_available: true,
      generated_in_zero_ms_mode: true,
      cognitive_mix: {
        consolidated_ratio: 1.0,
        friction_i_plus_1_ratio: 0.0,
        consolidated_items_count: 1,
        friction_items_count: 0,
      },
      blocks: [
        {
          block_order: 1,
          block_type: "consolidation_sprint",
          title_es: "Cierre Limpio en 1 Minuto (Consolidación sin Penalización)",
          allocated_seconds: 60,
          target_skill: "speaking",
          node_slug: "b2-speaking-scope-negotiation-03",
          missions_es: [],
          items: [
            {
              item_key: "b2_having_said_that_pivot",
              zone: "consolidated",
              target_modality: "spoken",
              prompt_en:
                "The prototype looks promising; having said that, latency is still above target.",
              explanation_es:
                "'Having said that' introduce un matiz crítico sin invalidar el logro previo.",
              cefr_level: "B2",
            },
          ],
        },
      ],
    };
  }

  const isExpress = targetMinutes <= 7;
  const isImmersion = targetMinutes >= 16;
  const mode = isExpress
    ? "express_5m"
    : isImmersion
      ? "immersion_20m_plus"
      : "standard_10m";

  const secs: [number, number, number, number] = isExpress
    ? [60, 90, 90, 60]
    : isImmersion
      ? [240, 300, 420, 240]
      : [120, 180, 180, 120];

  return {
    session_mode: mode,
    requested_minutes: targetMinutes,
    total_allocated_seconds: secs[0] + secs[1] + secs[2] + secs[3],
    cefr_target: "B2",
    weakest_skill_focus: "speaking",
    early_exit_1m_available: true,
    generated_in_zero_ms_mode: true,
    cognitive_mix: {
      consolidated_ratio: 0.7,
      friction_i_plus_1_ratio: 0.3,
      consolidated_items_count: 7,
      friction_items_count: 3,
    },
    blocks: [
      {
        block_order: 1,
        block_type: "error_rescue",
        title_es: "Paso 1: Repaso rápido de tus frases anteriores",
        allocated_seconds: secs[0],
        target_skill: "grammar",
        missions_es: [],
        items: [
          {
            item_key: "a1_boarding_pass_polite",
            zone: "consolidated",
            target_modality: "passive",
            prompt_en: "Could you show me your boarding pass and passport, please?",
            explanation_es:
              "Así te piden la tarjeta de embarque y el pasaporte en el aeropuerto.",
            cefr_level: "A1",
          },
        ],
      },
      {
        block_order: 2,
        block_type: "curriculum_input",
        title_es: "Paso 2: Lección del día — Aeropuerto y puerta de embarque",
        allocated_seconds: secs[1],
        target_skill: "listening",
        node_slug: "a1-travel-airport-boarding-01",
        missions_es: [],
        items: [
          {
            item_key: "a1_carry_on_bag",
            zone: "consolidated",
            target_modality: "passive",
            prompt_en: "This carry-on bag fits in the overhead bin.",
            explanation_es:
              "'Carry-on bag' es tu equipaje de mano que va contigo arriba.",
            cefr_level: "A1",
          },
          {
            item_key: "a1_gate_change",
            zone: "friction_i_plus_1",
            target_modality: "spoken",
            prompt_en: "There was a last-minute gate change to B14.",
            explanation_es:
              "'Gate change' significa que cambiaron la puerta de salida de tu vuelo.",
            cefr_level: "A1",
          },
        ],
      },
      {
        block_order: 3,
        block_type: "live_conversation",
        title_es: "Paso 3: Conversación guiada en voz alta",
        allocated_seconds: secs[2],
        target_skill: "speaking",
        node_slug: "a1-travel-airport-boarding-01",
        conversational_mode: "roleplay_3_missions",
        missions_es: [
          "Saludar con calma y entregar tu pasaporte",
          "Preguntar cuál es tu puerta de embarque",
          "Dar las gracias y despedirte con naturalidad",
        ],
        items: [],
      },
      {
        block_order: 4,
        block_type: "focused_writing",
        title_es: "Paso 4: Práctica corta de escritura",
        allocated_seconds: secs[3],
        target_skill: "writing",
        node_slug: "a1-travel-airport-boarding-01",
        writing_prompt_en:
          "Write 2 or 3 simple sentences telling a friend what city you are flying to and how long your layover is.",
        missions_es: [],
        items: [],
      },
    ],
  };
}
