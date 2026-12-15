import type { OperationsSupportUser, OperationsSupportUserCreate, SupportActivity, SupportEvent, SupportHealth } from "@/types/ops";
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
  HRDashboardAnalytics,
  AISummaryOut,
  AIQueryOut,
  AgentInvestigationOut,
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
  CandidateProfile,
  CandidateProfileCreate,
  CandidateProfileUpdate,
} from "@/types/hr";

import type {
  OperationsAdmin,
  OperationsHRUser,
  OperationsHRUserCreate,
  Organization,
  OrganizationCreate,
} from "@/types/ops";

import type {
  QuestionBankBulkSaveResponse,
  QuestionBankDifficulty,
  QuestionBankItem,
  QuestionBankItemCreate,
  QuestionBankItemUpdate,
  QuestionCategory,
  QuestionCategoryCreate,
  QuestionBankUsage,
  HRFeatures,
  KnowledgeDocument,
  QuestionSuggestion,
  QuestionSuggestionAccept,
  QuestionSuggestionAcceptResponse,
  QuestionSuggestionStatus,
  QuestionSuggestRequest,
  QuestionSuggestResponse,
} from "@/types/question-bank";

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
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

const API_ERROR_MESSAGES: Record<string, string> = {
  AUTH_REQUIRED: "برای ادامه، دوباره وارد حساب کاربری شوید.",
  CANDIDATE_AUTH_REQUIRED: "نشست داوطلب معتبر نیست. لطفاً از لینک دعوت دوباره وارد شوید.",
  INVALID_CREDENTIALS: "نام کاربری یا رمز عبور صحیح نیست.",
  EXAM_NOT_FOUND: "آزمون موردنظر پیدا نشد یا به آن دسترسی ندارید.",
  EXAM_NOT_EDITABLE: "فقط آزمونِ پیش‌نویس قابل ویرایش است.",
  EXAM_ALREADY_STARTED: "پس از شروع تلاش هر داوطلب، امکان بازگرداندن آزمون منتشرشده به پیش‌نویس وجود ندارد.",
  EXAM_HAS_ATTEMPTS: "پس از ایجاد تلاش داوطلب، تغییر یا حذف سؤال‌های آزمون امکان‌پذیر نیست.",
  EXAM_CANCELLED: "این آزمون لغو شده و امکان انجام این عملیات وجود ندارد.",
  EXAM_NOT_PUBLISHED: "برای انجام این عملیات، ابتدا باید آزمون منتشر شود.",
  INVALID_EXAM_STATE: "وضعیت فعلی آزمون اجازه انجام این عملیات را نمی‌دهد.",
  INVALID_LINK_WINDOW: "بازه اعتبار لینک معتبر نیست. زمان پایان باید پس از زمان شروع باشد.",
  LINK_WINDOW_EXPIRED: "بازه اعتبار لینک این آزمون به پایان رسیده است.",
  NO_QUESTIONS: "برای انتشار آزمون، ابتدا حداقل یک سؤال اضافه کنید.",
  INVALID_OPTIONS: "تعداد گزینه‌های یکی از سؤال‌ها معتبر نیست.",
  INVALID_CORRECT_OPTION: "پاسخ صحیح یکی از سؤال‌ها معتبر نیست.",
  QUESTION_NOT_FOUND: "سؤال موردنظر پیدا نشد.",
  QUESTION_BANK_ITEM_NOT_FOUND: "سؤال موردنظر در بانک پیدا نشد.",
  QUESTION_BANK_ITEM_ARCHIVED: "این سؤال در بانک بایگانی شده و قابل استفاده نیست.",
  QUESTION_BANK_INVALID_ANSWER_KEY: "برای سؤال بانک، یک گزینه صحیح معتبر ثبت نشده است.",
  INVALID_QUESTION_BANK_UPDATE: "اطلاعات ویرایش سؤال بانک معتبر نیست.",
  QUESTION_CATEGORY_NOT_FOUND: "دسته‌بندی موردنظر پیدا نشد.",
  QUESTION_CATEGORY_SLUG_EXISTS: "شناسه این دسته‌بندی قبلاً استفاده شده است.",
  INVALID_QUESTION_TEXT: "متن سؤال معتبر نیست.",
  INVALID_QUESTION_SCORE: "بارم سؤال معتبر نیست.",
  CANDIDATE_NOT_FOUND: "داوطلب موردنظر پیدا نشد.",
  CANDIDATE_PROFILE_NOT_FOUND: "پروفایل داوطلب موردنظر پیدا نشد.",
  CANDIDATE_PROFILE_ANONYMIZED: "دوره نگهداری این پروفایل به پایان رسیده و اطلاعات آن قابل بازیابی نیست.",
  CANDIDATE_PROFILE_INACTIVE: "پروفایل غیرفعال است و نمی‌توان آن را به آزمون اضافه کرد.",
  CANDIDATE_ALREADY_IN_EXAM: "این داوطلب قبلاً به آزمون اضافه شده است.",
  CANDIDATE_CONTACT_REQUIRED: "حداقل یک راه ارتباطی، ایمیل یا شماره تلفن، باید ثبت شده باشد.",
  INVALID_LINK: "لینک دعوت معتبر نیست یا وجود ندارد.",
  EXAM_UNAVAILABLE: "این آزمون در حال حاضر در دسترس نیست.",
  LINK_NOT_STARTED: "هنوز زمان شروع اعتبار لینک فرا نرسیده است.",
  LINK_EXPIRED: "مهلت استفاده از لینک دعوت به پایان رسیده است.",
  LINK_LOCKED: "این لینک موقتاً قفل شده است. کمی بعد دوباره تلاش کنید.",
  IDENTITY_REQUIRED: "برای ادامه، اطلاعات هویتی خواسته‌شده را وارد کنید.",
  IDENTITY_MISMATCH: "اطلاعات هویتی واردشده با اطلاعات ثبت‌شده برای این دعوت‌نامه مطابقت ندارد.",
  CONSENT_REQUIRED: "برای شروع آزمون، تأیید شرایط ضبط و نظارت الزامی است.",
  CONSENT_VERSION_UNSUPPORTED: "نسخه شرایط استفاده معتبر نیست. صفحه را تازه‌سازی کنید.",
  UNSUPPORTED_BROWSER: "برای شرکت در آزمون از نسخه پایدار Chrome یا Edge روی Windows دسکتاپ استفاده کنید.",
  RECORDING_PERMISSION_REQUIRED: "برای شروع آزمون، اجازه دسترسی به دوربین و اشتراک‌گذاری صفحه را فعال کنید.",
  ATTEMPT_ALREADY_FINISHED: "این تلاش قبلاً به پایان رسیده و امکان تغییر پاسخ‌ها وجود ندارد.",
  ATTEMPT_NOT_FOUND: "تلاش موردنظر پیدا نشد یا دیگر در دسترس نیست.",
  ATTEMPT_NOT_ACTIVE: "این تلاش در وضعیت فعال نیست و امکان انجام این عملیات وجود ندارد.",
  ATTEMPT_TIMED_OUT: "زمان آزمون به پایان رسیده است.",
  QUESTION_NOT_IN_ATTEMPT: "این سؤال متعلق به تلاش فعلی نیست.",
  BACK_NAVIGATION_BLOCKED: "بازگشت به سؤال قبلی مجاز نیست.",
  CURRENT_QUESTION_UNANSWERED: "برای رفتن به سؤال بعد، یک گزینه انتخاب کنید یا از سؤال بدون پاسخ عبور کنید.",
  INVALID_OPTION: "گزینه انتخاب‌شده برای این سؤال معتبر نیست.",
  NO_CURRENT_QUESTION: "سؤال فعالی برای انجام این عملیات وجود ندارد.",
  QUESTION_ALREADY_ANSWERED: "این سؤال قبلاً پاسخ داده شده است و امکان رد کردن آن وجود ندارد.",
  ATTEMPT_NOT_SUBMITTABLE: "این تلاش در وضعیت فعلی قابل ثبت نهایی نیست.",
  INVALID_ATTEMPT_STATE: "وضعیت فعلی تلاش اجازه انجام این عملیات را نمی‌دهد.",
  RECORDING_NOT_RESTORED: "ضبط دوربین و صفحه هنوز بازیابی نشده است. پس از برقراری هر دو، دوباره تلاش کنید.",
  RECORDING_PAUSED: "ضبط دوربین یا صفحه متوقف است. تا برقراری مجدد ضبط، امکان ثبت پاسخ وجود ندارد.",
  RECORDING_NOT_FOUND: "فایل یا اطلاعات ضبط موردنظر پیدا نشد.",
  RECORDING_INCOMPLETE: "ضبط کامل و قابل پخشی برای این تلاش موجود نیست.",
  RECORDING_CLOSED: "این بخش از ضبط بسته شده و امکان بارگذاری بیشتر وجود ندارد.",
  INVALID_RECORDING_STORAGE_KEY: "مسیر ذخیره‌سازی فایل ضبط معتبر نیست.",
  INVALID_RECORDING_CHUNK: "بخش ارسالی ضبط معتبر نیست.",
  EMPTY_RECORDING_CHUNK: "بخش ارسالی ضبط خالی است.",
  RECORDING_CHUNK_TOO_LARGE: "حجم بخش ارسالی ضبط بیش از حد مجاز است.",
  RECORDING_TOO_LARGE: "حجم فایل ضبط بیش از حد مجاز است.",
  ATTEMPT_RECORDING_QUOTA_EXCEEDED: "سقف مجاز فضای ضبط این تلاش به پایان رسیده است.",
  RECORDING_CHUNK_CONFLICT: "این بخش ضبط قبلاً با اطلاعات متفاوتی ثبت شده است.",
  RECORDING_CHUNKS_INCOMPLETE: "همه بخش‌های ضبط دریافت نشده‌اند. لطفاً اتصال را بررسی و دوباره تلاش کنید.",
  INVALID_RECORDING_EVENT: "رخداد ضبط ارسالی معتبر نیست.",
  CONCURRENT_SESSION: "این لینک در نشست دیگری فعال است. نشست هم‌زمان مجاز نیست.",
  SESSION_REPLACED: "نشست شما با ورود از دستگاه یا پنجره دیگری جایگزین شده است.",
  EVENT_METADATA_TOO_LARGE: "اطلاعات رخداد بیش از اندازه مجاز است.",
  INVALID_DECISION_FILTER: "فیلتر تصمیم HR معتبر نیست.",
  DECISION_NOT_ALLOWED: "ثبت تصمیم HR فقط برای تلاش‌های پایان‌یافته مجاز است.",
  EMPTY_IMAGE: "فایل تصویر خالی است.",
  IMAGE_TOO_LARGE: "حجم تصویر بیش از حد مجاز است.",
  INVALID_IMAGE_FORMAT: "فرمت تصویر پشتیبانی نمی‌شود. از PNG، JPEG یا WebP استفاده کنید.",
  CSRF_ORIGIN_REJECTED: "درخواست از مبدأ مجاز ارسال نشده است. صفحه را تازه‌سازی و دوباره تلاش کنید.",
  FEATURE_DISABLED: "این قابلیت در این استقرار فعال نیست.",
  KNOWLEDGE_FILE_TYPE: "فقط فایل‌های ‎.txt و ‎.md پذیرفته می‌شوند.",
  KNOWLEDGE_FILE_TOO_LARGE: "حجم سند باید حداکثر ۲۰۰ کیلوبایت باشد.",
  KNOWLEDGE_FILE_ENCODING: "فایل باید متنی با کدگذاری UTF-8 باشد.",
  KNOWLEDGE_FILE_REQUIRED: "یک فایل ‎.txt یا ‎.md انتخاب کنید.",
  KNOWLEDGE_DOCUMENT_INVALID: "عنوان و متن سند الزامی است.",
  KNOWLEDGE_DOCUMENT_NOT_FOUND: "سند دانش پیدا نشد.",
  SUGGESTION_NOT_FOUND: "پیشنهاد سؤال پیدا نشد.",
  SUGGESTION_ALREADY_DECIDED: "درباره‌ی این پیشنهاد قبلاً تصمیم گرفته شده است.",
  INVALID_SUGGESTION_EDIT: "سؤال ویرایش‌شده معتبر نیست؛ متن، گزینه‌ها و پاسخ درست را بررسی کنید.",
  HTTP_ERROR: "درخواست معتبر نیست. لطفاً اطلاعات واردشده را بررسی کنید.",
  INTERNAL_ERROR: "خطای غیرمنتظره‌ای در سرور رخ داد. لطفاً کمی بعد دوباره تلاش کنید.",
  NETWORK_ERROR: "ارتباط با سرور برقرار نشد. اتصال اینترنت و در دسترس بودن سامانه را بررسی کنید.",
};

function apiErrorMessage(status: number, code: string): string {
  const knownMessage = API_ERROR_MESSAGES[code];
  if (knownMessage) return knownMessage;

  if (status === 0) return API_ERROR_MESSAGES.NETWORK_ERROR;
  if (status === 401) return "نشست شما معتبر نیست یا به پایان رسیده است. دوباره وارد شوید.";
  if (status === 403) return "اجازه انجام این عملیات را ندارید.";
  if (status === 404) return "مورد درخواستی پیدا نشد یا دیگر در دسترس نیست.";
  if (status === 409) return "این عملیات با وضعیت فعلی اطلاعات سازگار نیست.";
  if (status === 413) return "حجم اطلاعات یا فایل ارسالی بیش از حد مجاز است.";
  if (status === 422) return "اطلاعات ارسالی معتبر نیست. لطفاً فیلدها را بررسی کنید.";
  if (status === 429) return "تعداد درخواست‌ها بیش از حد مجاز است. کمی بعد دوباره تلاش کنید.";
  if (status >= 500) return API_ERROR_MESSAGES.INTERNAL_ERROR;
  return "انجام عملیات با مشکل مواجه شد. لطفاً دوباره تلاش کنید.";
}

function toApiError(status: number, data: unknown): ApiError {
  const body = data as { error?: { code?: unknown } } | null;
  const code = typeof body?.error?.code === "string" ? body.error.code : "HTTP_ERROR";
  return new ApiError(status, code, apiErrorMessage(status, code));
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers,
      credentials: "include",
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "NETWORK_ERROR", apiErrorMessage(0, "NETWORK_ERROR"));
  }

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
    throw toApiError(response.status, data);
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

  // Operations panel (separate cookie and authentication boundary)
  operationsLogin: (username: string, password: string) =>
    request<{ user: OperationsAdmin }>("/ops/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),

  operationsLogout: () =>
    request<void>("/ops/auth/logout", { method: "POST" }),

  getOperationsAdmin: () =>
    request<OperationsAdmin>("/ops/auth/me"),

  getOrganizations: () =>
    request<Organization[]>("/ops/organizations"),

  createOrganization: (payload: OrganizationCreate) =>
    request<Organization>("/ops/organizations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getOrganizationHRUsers: (organizationId: string) =>
    request<OperationsHRUser[]>("/ops/organizations/" + encodeURIComponent(organizationId) + "/hr-users"),

  createOrganizationHRUser: (organizationId: string, payload: OperationsHRUserCreate) =>
    request<OperationsHRUser>("/ops/organizations/" + encodeURIComponent(organizationId) + "/hr-users", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  setHRUserActive: (hrUserId: string, active: boolean) =>
    request<OperationsHRUser>("/ops/hr-users/" + encodeURIComponent(hrUserId) + "/active?active=" + String(active), {
      method: "PATCH",
    }),

  getSupportUsers: () =>
    request<OperationsSupportUser[]>("/ops/support-users"),

  createSupportUser: (payload: OperationsSupportUserCreate) =>
    request<OperationsSupportUser>("/ops/support-users", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  setSupportUserActive: (supportUserId: string, active: boolean) =>
    request<OperationsSupportUser>("/ops/support-users/" + encodeURIComponent(supportUserId) + "/active?active=" + String(active), {
      method: "PATCH",
    }),

  getSupportHealth: () =>
    request<SupportHealth>("/ops/support/health"),

  getSupportEvents: (limit = 50) =>
    request<SupportEvent[]>("/ops/support/events?limit=" + String(limit)),

  getSupportActivity: (hours = 24) =>
    request<SupportActivity>("/ops/support/activity?hours=" + String(hours)),

  // HR Exams
  getExams: () =>
    request<Exam[]>("/exams"),

  getDashboardSummary: () =>
    request<HRDashboardSummary>("/hr/dashboard/summary"),

  getDashboardAnalytics: () =>
    request<HRDashboardAnalytics>("/hr/dashboard/analytics"),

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

  unpublishExam: (examId: string) =>
    request<Exam>(`/exams/${encodeURIComponent(examId)}/unpublish`, {
      method: "POST",
    }),

  // HR Excel export: binary response, with filename from Content-Disposition.
  downloadExamExcel: async (examId: string) => {
    const response = await fetch(
      `${API_BASE}/hr/reports/excel?exam_id=${encodeURIComponent(examId)}`,
      { credentials: "include", cache: "no-store" }
    );
    if (!response.ok) {
      let body: unknown = null;
      try {
        body = await response.json();
      } catch {
        body = null;
      }
      const error = toApiError(response.status, body);
      if (error.code === "HTTP_ERROR" && response.status >= 500) {
        throw new ApiError(error.status, error.code, "دریافت فایل Excel با خطای سرور مواجه شد. لطفاً کمی بعد دوباره تلاش کنید.");
      }
      throw error;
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

  // HR Question Bank
  getQuestionCategories: () =>
    request<QuestionCategory[]>("/hr/question-categories"),

  createQuestionCategory: (payload: QuestionCategoryCreate) =>
    request<QuestionCategory>("/hr/question-categories", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getQuestionBankUsage: (itemId: string) =>
    request<QuestionBankUsage[]>("/hr/question-bank/" + encodeURIComponent(itemId) + "/usage"),

  getQuestionBank: (filters?: {
    search?: string;
    categoryId?: string;
    difficulty?: QuestionBankDifficulty;
    includeArchived?: boolean;
    limit?: number;
    offset?: number;
  }) => {
    const query = new URLSearchParams();
    if (filters?.search) query.set("search", filters.search);
    if (filters?.categoryId) query.set("category_id", filters.categoryId);
    if (filters?.difficulty) query.set("difficulty", filters.difficulty);
    if (filters?.includeArchived) query.set("include_archived", "true");
    if (filters?.limit) query.set("limit", String(filters.limit));
    if (filters?.offset) query.set("offset", String(filters.offset));
    const suffix = query.toString();
    return request<QuestionBankItem[]>("/hr/question-bank" + (suffix ? "?" + suffix : ""));
  },

  createQuestionBankItem: (payload: QuestionBankItemCreate) =>
    request<QuestionBankItem>("/hr/question-bank", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateQuestionBankItem: (itemId: string, payload: QuestionBankItemUpdate) =>
    request<QuestionBankItem>("/hr/question-bank/" + encodeURIComponent(itemId), {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  archiveQuestionBankItem: (itemId: string) =>
    request<QuestionBankItem>("/hr/question-bank/" + encodeURIComponent(itemId) + "/archive", {
      method: "POST",
    }),

  addBankQuestionToExam: (examId: string, itemId: string) =>
    request<Question>("/hr/exams/" + encodeURIComponent(examId) + "/questions/from-bank/" + encodeURIComponent(itemId), {
      method: "POST",
    }),

  saveExamQuestionsToBank: (
    examId: string,
    questionIds: string[],
    options?: { categoryId?: string; difficulty?: QuestionBankDifficulty; skill?: string }
  ) =>
    request<QuestionBankBulkSaveResponse>("/hr/exams/" + encodeURIComponent(examId) + "/questions/save-to-bank", {
      method: "POST",
      body: JSON.stringify({
        question_ids: questionIds,
        category_id: options?.categoryId ?? null,
        difficulty: options?.difficulty ?? "MEDIUM",
        skill: options?.skill ?? null,
      }),
    }),

  // HR feature flags and the question author agent (Spec 11, extra beyond the MVP)
  getHRFeatures: () =>
    request<HRFeatures>("/hr/features"),

  getKnowledgeDocuments: () =>
    request<KnowledgeDocument[]>("/hr/knowledge/documents"),

  createKnowledgeDocument: (title: string, text: string) =>
    request<KnowledgeDocument>("/hr/knowledge/documents", {
      method: "POST",
      body: JSON.stringify({ title, text }),
    }),

  uploadKnowledgeDocument: (file: File, title?: string) => {
    const form = new FormData();
    form.append("file", file);
    if (title) form.append("title", title);
    return request<KnowledgeDocument>("/hr/knowledge/documents", { method: "POST", body: form });
  },

  deactivateKnowledgeDocument: (documentId: string) =>
    request<KnowledgeDocument>("/hr/knowledge/documents/" + encodeURIComponent(documentId), {
      method: "DELETE",
    }),

  suggestQuestions: (payload: QuestionSuggestRequest) =>
    request<QuestionSuggestResponse>("/hr/question-author/suggest", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getQuestionSuggestions: (status: QuestionSuggestionStatus = "PENDING") =>
    request<QuestionSuggestion[]>("/hr/question-author/suggestions?status=" + encodeURIComponent(status)),

  acceptQuestionSuggestion: (suggestionId: string, payload: QuestionSuggestionAccept) =>
    request<QuestionSuggestionAcceptResponse>("/hr/question-author/suggestions/" + encodeURIComponent(suggestionId) + "/accept", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  rejectQuestionSuggestion: (suggestionId: string) =>
    request<QuestionSuggestion>("/hr/question-author/suggestions/" + encodeURIComponent(suggestionId) + "/reject", {
      method: "POST",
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

  // HR Candidate Bank
  findPossibleDuplicateCandidateProfiles: (filters: { email?: string | null; phone?: string | null; excludeProfileId?: string | null }) => {
    const query = new URLSearchParams();
    if (filters.email) query.set("email", filters.email);
    if (filters.phone) query.set("phone", filters.phone);
    if (filters.excludeProfileId) query.set("exclude_profile_id", filters.excludeProfileId);
    return request<CandidateProfile[]>("/hr/candidate-bank/possible-duplicates?" + query.toString());
  },

  getCandidateBank: (filters?: { search?: string; includeInactive?: boolean; limit?: number; offset?: number }) => {
    const query = new URLSearchParams();
    if (filters?.search) query.set("search", filters.search);
    if (filters?.includeInactive) query.set("include_inactive", "true");
    if (filters?.limit) query.set("limit", String(filters.limit));
    if (filters?.offset) query.set("offset", String(filters.offset));
    const suffix = query.toString();
    return request<CandidateProfile[]>("/hr/candidate-bank" + (suffix ? "?" + suffix : ""));
  },

  createCandidateProfile: (payload: CandidateProfileCreate) =>
    request<CandidateProfile>("/hr/candidate-bank", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateCandidateProfile: (profileId: string, payload: CandidateProfileUpdate) =>
    request<CandidateProfile>("/hr/candidate-bank/" + encodeURIComponent(profileId), {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  addCandidateProfileToExam: (examId: string, profileId: string) =>
    request<Candidate>(`/hr/exams/${encodeURIComponent(examId)}/candidates/from-bank/${encodeURIComponent(profileId)}`, {
      method: "POST",
    }),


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

  nextQuestion: (attemptId: string) =>
    request<AttemptStateOut>(`/candidate/attempts/${attemptId}/next-question`, {
      method: "POST",
    }),

  skipCurrentQuestion: (attemptId: string) =>
    request<AttemptStateOut>(`/candidate/attempts/${attemptId}/skip-current`, {
      method: "POST",
    }),

  submitAttempt: (attemptId: string) =>
    request<{ status: import("@/types/api").AttemptStatus; finished_at: string }>(
      `/candidate/attempts/${attemptId}/submit`,
      { method: "POST" }
    ),

  getHRAttempts: (
    examId?: string,
    filters?: { status?: string; recording?: "COMPLETE" | "INCOMPLETE"; decision?: string }
  ) => {
    const query = new URLSearchParams();
    if (examId) query.set("exam_id", examId);
    if (filters?.status) query.set("attempt_status", filters.status);
    if (filters?.recording) query.set("recording_complete", String(filters.recording === "COMPLETE"));
    if (filters?.decision) query.set("decision", filters.decision);
    const queryString = query.toString();
    const suffix = queryString ? `?${queryString}` : "";
    return request<AttemptListItemOut[]>(`/hr/attempts${suffix}`);
  },

  getHRAttemptDetail: (attemptId: string) =>
    request<AttemptDetailOut>(`/hr/attempts/${encodeURIComponent(attemptId)}`),

  getAttemptAISummary: (attemptId: string) =>
    request<AISummaryOut>(`/hr/attempts/${encodeURIComponent(attemptId)}/ai-summary`, { method: "POST" }),

  queryHRReport: (examId: string, question: string) =>
    request<AIQueryOut>("/hr/reports/query", {
      method: "POST",
      body: JSON.stringify({ exam_id: examId, question }),
    }),

  investigateHR: (examId: string, question: string) =>
    request<AgentInvestigationOut>("/hr/agent/investigate", {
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
