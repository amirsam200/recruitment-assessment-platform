import type {
  AttemptStateOut,
  CandidateLinkPublicOut,
  EventType,
  RecordingOut,
  RecordingStartResponse,
  RecordingType,
} from "@/types/api";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    credentials: "include",
    cache: "no-store",
  });

  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }

  if (!response.ok) {
    const body = data as { error?: { code?: string; message?: string } } | null;
    throw new ApiError(
      response.status,
      body?.error?.code ?? "HTTP_ERROR",
      body?.error?.message ?? "خطایی در ارتباط با سرور رخ داد."
    );
  }
  return data as T;
}

export const api = {
  inspectLink: (token: string) =>
    request<CandidateLinkPublicOut>(`/candidate-links/${encodeURIComponent(token)}`),

  verifyIdentity: (token: string, payload: { email?: string; phone?: string }) =>
    request<{ verified: boolean }>(`/candidate-links/${encodeURIComponent(token)}/verify`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  consent: (token: string, accepted: boolean, consentVersion: string) =>
    request<{ accepted: boolean; consent_version: string; accepted_at: string | null }>(
      `/candidate-links/${encodeURIComponent(token)}/consent`,
      {
        method: "POST",
        body: JSON.stringify({ accepted, consent_version: consentVersion }),
      }
    ),

  startAttempt: (token: string, preflight: { browser_supported: boolean; camera_granted: boolean; screen_granted: boolean }) =>
    request<import("@/types/api").AttemptOut>(`/candidate-links/${encodeURIComponent(token)}/start`, {
      method: "POST",
      body: JSON.stringify({ preflight }),
    }),

  getAttempt: (attemptId: string) =>
    request<AttemptStateOut>(`/candidate/attempts/${attemptId}`),

  saveAnswer: (attemptId: string, questionId: string, optionId: string) =>
    request(`/candidate/attempts/${attemptId}/answers/${questionId}`, {
      method: "PUT",
      body: JSON.stringify({ option_id: optionId }),
    }),

  submitAttempt: (attemptId: string) =>
    request<{ status: import("@/types/api").AttemptStatus; finished_at: string }>(
      `/candidate/attempts/${attemptId}/submit`,
      { method: "POST" }
    ),

  createEvent: (attemptId: string, type: EventType, durationMs?: number, metadata?: Record<string, unknown>) =>
    request(`/candidate/attempts/${attemptId}/events`, {
      method: "POST",
      body: JSON.stringify({ type, duration_ms: durationMs, metadata }),
    }),

  startRecording: (attemptId: string, type: RecordingType) =>
    request<RecordingStartResponse>(`/candidate/attempts/${attemptId}/recordings/start`, {
      method: "POST",
      body: JSON.stringify({ type }),
    }),

  uploadRecordingChunk: async (recordingId: string, blob: Blob) => {
    const form = new FormData();
    form.append("file", blob, `chunk-${Date.now()}.webm`);
    return request<RecordingOut>(`/candidate/recordings/${recordingId}/upload`, {
      method: "POST",
      body: form,
    });
  },

  completeRecording: (recordingId: string) =>
    request<RecordingOut>(`/candidate/recordings/${recordingId}/complete`, {
      method: "POST",
      body: JSON.stringify({ ended_at: new Date().toISOString() }),
    }),
};

export function getApiBase() {
  return API_BASE;
}
