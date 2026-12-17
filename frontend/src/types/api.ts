export type AttemptStatus =
  | "NOT_STARTED"
  | "IN_PROGRESS"
  | "SUBMITTED"
  | "TIMED_OUT"
  | "INTERRUPTED"
  | "CANCELLED";

export type RecordingType = "CAMERA" | "SCREEN";
export type EventType =
  | "TAB_HIDDEN"
  | "TAB_VISIBLE"
  | "COPY"
  | "PASTE"
  | "CUT"
  | "IDLE_STARTED"
  | "IDLE_ENDED"
  | "FULLSCREEN_EXIT"
  | "CAMERA_INTERRUPTED"
  | "SCREEN_INTERRUPTED"
  | "RECORDING_RESUMED"
  | "NETWORK_OFFLINE"
  | "NETWORK_ONLINE"
  | "REENTERED"
  | "CONCURRENT_SESSION_BLOCKED"
  | "PERSON_NOT_DETECTED"
  | "PERSON_DETECTED";

export interface CandidateLinkPublicOut {
  valid: boolean;
  exam_title?: string | null;
  candidate_name?: string | null;
  requires_identity: boolean;
}

export interface AttemptOut {
  id: string;
  exam_id: string;
  candidate_id: string;
  status: AttemptStatus;
  started_at: string | null;
  deadline_at: string | null;
  paused_at: string | null;
  finished_at: string | null;
  current_question_index: number;
  score: string | number | null;
  max_score: string | number | null;
  recording_status: string | null;
}

export interface CandidateAttemptOut {
  id: string;
  exam_id: string;
  candidate_id: string;
  status: AttemptStatus;
  started_at: string | null;
  deadline_at: string | null;
  paused_at: string | null;
  finished_at: string | null;
  current_question_index: number;
  consent_version: string | null;
}

export interface OptionOut {
  id: string;
  text: string;
  image_url: string | null;
  display_order: number;
}

export interface CandidateQuestion {
  id: string;
  text: string;
  image_url: string | null;
  options: OptionOut[];
}

export interface AttemptQuestionOut {
  position: number;
  question: CandidateQuestion;
  selected_option_id: string | null;
}

export interface AnswerOut {
  question_id: string;
  option_id: string;
  answered_at: string;
}

export interface AttemptStateOut {
  attempt: CandidateAttemptOut;
  current_question: AttemptQuestionOut | null;
  answers: AnswerOut[];
  total_questions: number;
}

export interface RecordingStartResponse {
  recording_id: string;
  type: RecordingType;
  upload_url: string;
}

export interface RecordingOut {
  id: string;
  type: RecordingType;
  segment_no: number;
  status: string;
  is_complete: boolean;
  started_at: string | null;
  ended_at: string | null;
}


export interface CandidateOut {
  id: string;
  first_name: string;
  last_name: string;
  email: string | null;
  phone: string | null;
}

export interface AttemptListItemOut {
  attempt: AttemptOut;
  candidate: CandidateOut;
  decision: HRDecisionValue | null;
}

export interface EventOut {
  id: string;
  type: EventType;
  started_at: string;
  duration_ms: number | null;
  metadata: Record<string, unknown> | null;
}

export type HRDecisionValue = "ACCEPT" | "REJECT" | "NEEDS_REVIEW";

export interface HRDecisionOut {
  decision: HRDecisionValue;
  decided_by: string;
  decided_at: string;
}

export interface HRDecisionRequest {
  decision: HRDecisionValue;
}

export interface AttemptDetailOut {
  attempt: AttemptOut;
  candidate: CandidateOut;
  events: EventOut[];
  recordings: RecordingOut[];
  decision: HRDecisionOut | null;
  answers: AnswerOut[];
}


export interface HRDashboardSummary {
  active_exams: number;
  total_candidates: number;
  completed_attempts: number;
  pending_decisions: number;
}


export interface HRDashboardExamAnalytics {
  exam_id: string;
  title: string;
  status: "CREATED" | "PUBLISHED" | "CANCELLED";
  candidate_count: number;
  attempt_count: number;
  started_attempts: number;
  start_rate: number;
  completed_attempts: number;
  scored_attempts: number;
  average_score_percentage: number | null;
  completion_rate: number;
  pending_decisions: number;
  decisions: Record<"ACCEPT" | "REJECT" | "NEEDS_REVIEW", number>;
  status_counts: Record<AttemptStatus, number>;
}

export interface HRDashboardAnalyticsSummary {
  total_exams: number;
  active_exams: number;
  total_candidates: number;
  total_attempts: number;
  started_attempts: number;
  start_rate: number;
  completed_attempts: number;
  scored_attempts: number;
  average_score_percentage: number | null;
  completion_rate: number;
  pending_decisions: number;
  decisions: Record<"ACCEPT" | "REJECT" | "NEEDS_REVIEW", number>;
  status_counts: Record<AttemptStatus, number>;
}

export interface HRDashboardAnalytics {
  summary: HRDashboardAnalyticsSummary;
  exams: HRDashboardExamAnalytics[];
}

export interface AIQueryOut {
  supported: boolean;
  intent: string | null;
  result: Record<string, unknown> | null;
  answer: string | null;
  answer_source: "model" | "template" | null;
  reason: string | null;
}


export interface AISummaryOut {
  available: boolean;
  summary: string | null;
  reason: string | null;
}



export type AgentStepKind = "plan" | "act" | "observe" | "replan" | "finish";

export interface AgentStep {
  kind: AgentStepKind;
  text_fa: string;
  tool?: string;
  args?: Record<string, unknown>;
  row_count?: number;
  summary_fa?: string;
}

export interface AgentEvidence {
  attempt_id: string;
  candidate_name: string;
  score_pct: number | null;
  status: string;
  recording: string;
  event_count: number;
  decision: HRDecisionValue | null;
  reason_fa: string;
}

export interface AgentInvestigationOut {
  planner: "rules" | "llm";
  model: string | null;
  fallback_reason: string | null;
  usage_run_id: string | null;
  goal: string | null;
  supported: boolean;
  steps: AgentStep[];
  answer_fa: string;
  evidence: AgentEvidence[];
  disclaimer_fa: string;
}
