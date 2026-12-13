import type {
  AttemptStateOut,
  CandidateAttemptOut,
  AttemptListItemOut,
  AttemptDetailOut,
  HRDecisionRequest,
  HRDecisionOut,
  CandidateLinkPublicOut,
  EventType,
  RecordingOut,
  RecordingStartResponse,
  RecordingType,
  HRDashboardSummary,
  AISummaryOut,
  AIQueryOut,
} from "@/types/api";

import type {
  HRUser,
  LoginResponse,
  Exam,
  ExamDetail,
  ExamCreate,
  ExamUpdate,
  Question,
  QuestionCreate,
  QuestionUpdate,
  Candidate,
  CandidateCreate,
  CandidateLink,
} from "@/types/hr";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";
const API_ORIGIN = new URL(API_BASE).origin;

export function getImageUrl(imageUrl: string | null | undefined): string | null {
  if (!imageUrl) return null;

  if (imageUrl.startsWith("http://") || imageUrl.startsWith("https://")) {
    return imageUrl;
  }

  return `${API_ORIGIN}${imageUrl.startsWith("/") ? "" : "/"}${imageUrl}`;
}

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


  // HR Authentication
  login: (username: string, password: string) =>
    request<LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),

  logout: () =>
    request<void>("/auth/logout", {
      method: "POST",
    }),

  getCurrentHR: () =>
    request<HRUser>("/auth/me"),

  // HR Exams
  getExams: () =>
    request<Exam[]>("/exams"),

  getDashboardSummary: () =>
    request<HRDashboardSummary>("/hr/dashboard/summary"),

  getExam: (examId: string) =>
    request<ExamDetail>(`/exams/${encodeURIComponent(examId)}`),

  createExam: (payload: ExamCreate) =>
    request<Exam>("/exams", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateExam: (examId: string, payload: ExamUpdate) =>
    request<Exam>(`/exams/${encodeURIComponent(examId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  publishExam: (examId: string) =>
    request<Exam>(`/exams/${encodeURIComponent(examId)}/publish`, {
      method: "POST",
    }),

  // HR Excel export: binary response, with filename from Content-Disposition.
  downloadExamExcel: async (examId: string) => {
    const response = await fetch(
      `${API_BASE}/hr/reports/excel?exam_id=${encodeURIComponent(examId)}`,
      { credentials: "include", cache: "no-store" }
    );
    if (!response.ok) {
      let body: { error?: { code?: string; message?: string } } | null = null;
      try {
        body = await response.json();
      } catch {
        body = null;
      }
      throw new ApiError(
        response.status,
        body?.error?.code ?? "HTTP_ERROR",
        body?.error?.message ?? "دریافت فایل Excel با مشکل مواجه شد."
      );
    }
    const disposition = response.headers.get("Content-Disposition") ?? "";
    const match = disposition.match(/filename="?([^";]+)"?/i);
    return { blob: await response.blob(), filename: match?.[1] ?? `exam_${examId}.xlsx` };
  },

  cancelExam: (examId: string) =>
    request<Exam>(`/exams/${encodeURIComponent(examId)}/cancel`, {
      method: "POST",
    }),

    // HR Image Upload
    uploadImage: (file: File) => {
      const formData = new FormData();
      formData.append("file", file);

      return request<{ filename: string; image_url: string }>("/hr/images", {
        method: "POST",
        body: formData,
      });
    },
    // HR Questions
  createQuestion: (examId: string, payload: QuestionCreate) =>
    request<Question>(`/exams/${encodeURIComponent(examId)}/questions`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateQuestion: (questionId: string, payload: QuestionUpdate) =>
    request<Question>(`/questions/${encodeURIComponent(questionId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteQuestion: (questionId: string) =>
    request<void>(`/questions/${encodeURIComponent(questionId)}`, {
      method: "DELETE",
    }),

  // HR Candidates
  getCandidates: (examId: string) =>
    request<Candidate[]>(`/exams/${encodeURIComponent(examId)}/candidates`),

  createCandidate: (examId: string, payload: CandidateCreate) =>
    request<Candidate>(`/exams/${encodeURIComponent(examId)}/candidates`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  createCandidateLink: (examId: string, candidateId: string) =>
    request<CandidateLink>(
      `/exams/${encodeURIComponent(examId)}/candidates/${encodeURIComponent(candidateId)}/link`,
      { method: "POST" }
    ),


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
    request<CandidateAttemptOut>(`/candidate-links/${encodeURIComponent(token)}/start`, {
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

  getHRAttempts: (examId: string) =>
    request<AttemptListItemOut[]>(`/hr/attempts?exam_id=${encodeURIComponent(examId)}`),

  getHRAttemptDetail: (attemptId: string) =>
    request<AttemptDetailOut>(`/hr/attempts/${encodeURIComponent(attemptId)}`),

  getAttemptAISummary: (attemptId: string) =>
    request<AISummaryOut>(`/hr/attempts/${encodeURIComponent(attemptId)}/ai-summary`, { method: "POST" }),

  queryHRReport: (examId: string, question: string) =>
    request<AIQueryOut>("/hr/reports/query", {
      method: "POST",
      body: JSON.stringify({ exam_id: examId, question }),
    }),

  setHRDecision: (attemptId: string, payload: HRDecisionRequest) =>
    request<HRDecisionOut>(`/hr/attempts/${encodeURIComponent(attemptId)}/decision`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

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

  uploadRecordingChunk: async (recordingId: string, blob: Blob, sequence: number, chunkId: string) => {
    const form = new FormData();
    form.append("file", blob, `chunk-${sequence}.webm`);
    const query = new URLSearchParams({ sequence: String(sequence), chunk_id: chunkId });
    return request<RecordingOut>(`/candidate/recordings/${recordingId}/upload?${query.toString()}`, {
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
