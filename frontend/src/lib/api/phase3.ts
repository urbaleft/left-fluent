import type {
  CATFinalizeResponse,
  CATStartResponse,
  CATStepResponse,
  CATTraceEntry,
  EvaluateWritingResponse,
  ExportPromptResponse,
  ImportReportResponse,
} from "@/types/api";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "";

async function authedJsonFetch<T>(
  path: string,
  token: string,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Content-Type", "application/json");
  headers.set("Authorization", `Bearer ${token}`);

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (typeof body.detail === "string") {
        detail = body.detail;
      }
    } catch {
      // Fallback status
    }
    throw new Error(detail);
  }

  return (await res.json()) as T;
}

export async function startCatPlacement(
  token: string,
): Promise<CATStartResponse> {
  return authedJsonFetch<CATStartResponse>("/api/v1/cat/start", token, {
    method: "POST",
  });
}

export async function submitCatStep(
  payload: {
    item_id: string;
    user_answer: string;
    response_time_ms: number;
    current_difficulty: number;
    trace: CATTraceEntry[];
  },
  token: string,
): Promise<CATStepResponse> {
  return authedJsonFetch<CATStepResponse>("/api/v1/cat/step", token, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function finalizeCatPlacement(
  payload: {
    trace: CATTraceEntry[];
    oral_transcript: string;
    duration_seconds: number;
  },
  token: string,
): Promise<CATFinalizeResponse> {
  return authedJsonFetch<CATFinalizeResponse>("/api/v1/cat/finalize", token, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function evaluateWritingSubmission(
  payload: {
    prompt_text: string;
    original_text: string;
    node_slug?: string;
  },
  token: string,
): Promise<EvaluateWritingResponse> {
  return authedJsonFetch<EvaluateWritingResponse>(
    "/api/v1/writing/evaluate",
    token,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function savePhraseToSrs(
  payload: {
    lexeme: string;
    context_example_en: string;
    meaning_es: string;
  },
  token: string,
): Promise<{ item_key: string; already_existed: boolean }> {
  return authedJsonFetch<{ item_key: string; already_existed: boolean }>(
    "/api/v1/writing/save-phrase",
    token,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function exportUltraBridgePrompt(
  token: string,
): Promise<ExportPromptResponse> {
  return authedJsonFetch<ExportPromptResponse>(
    "/api/v1/ultra-bridge/export-prompt",
    token,
    { method: "GET" },
  );
}

export async function importUltraBridgeReport(
  rawReport: string,
  token: string,
): Promise<ImportReportResponse> {
  return authedJsonFetch<ImportReportResponse>(
    "/api/v1/ultra-bridge/import-report",
    token,
    {
      method: "POST",
      body: JSON.stringify({ raw_report: rawReport }),
    },
  );
}
