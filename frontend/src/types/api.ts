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
  | "NETWORK_ONLINE";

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
  finished_at: string | null;
  current_question_index: number;
  score: string | number | null;
  max_score: string | number | null;
  recording_status: string | null;
}

export interface OptionOut {
  id: string;
  text: string;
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
  attempt: AttemptOut;
  current_question: AttemptQuestionOut | null;
  answers: AnswerOut[];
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
