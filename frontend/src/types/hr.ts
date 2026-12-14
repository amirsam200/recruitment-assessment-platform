
export interface HRUser {
  id: string;
  name: string;
  username: string;
}

export interface LoginResponse {
  user: HRUser;
}

export type ExamStatus = "CREATED" | "PUBLISHED" | "CANCELLED";

export interface Exam {
  id: string;
  title: string;
  status: ExamStatus;
  duration_minutes: number;
  link_start_at: string;
  link_end_at: string;
}

export interface ExamCreate {
  title: string;
  duration_minutes: number;
  link_start_at: string;
  link_end_at: string;
}

export interface ExamUpdate {
  title?: string | null;
  duration_minutes?: number | null;
  link_start_at?: string | null;
  link_end_at?: string | null;
}

export interface QuestionOption {
  id: string;
  text: string;
  image_url: string | null;
  display_order: number;
}

export interface Question {
  id: string;
  text: string;
  image_url: string | null;
  score: string;
  correct_option_id: string | null;
  options: QuestionOption[];
}

export interface QuestionCreate {
  text: string;
  image_url?: string | null;
  score: number;
  options: {
    text: string;
    image_url?: string | null;
    display_order: number;
  }[];
  correct_option_index: number;
}

export interface QuestionUpdate {
  text?: string;
  image_url?: string | null;
  score?: number;
  options?: {
    text: string;
    image_url?: string | null;
    display_order: number;
  }[];
  correct_option_index?: number;
}

export interface Candidate {
  id: string;
  profile_id?: string | null;
  first_name: string;
  last_name: string;
  email: string | null;
  phone: string | null;
}

export interface CandidateCreate {
  first_name: string;
  last_name: string;
  email?: string | null;
  phone?: string | null;
}

export interface CandidateProfile {
  id: string;
  first_name: string;
  last_name: string;
  email: string | null;
  phone: string | null;
  is_active: boolean;
  anonymized_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CandidateProfileCreate {
  first_name: string;
  last_name: string;
  email?: string | null;
  phone?: string | null;
}

export interface CandidateProfileUpdate {
  first_name?: string;
  last_name?: string;
  email?: string | null;
  phone?: string | null;
  is_active?: boolean;
}

export interface CandidateLink {
  candidate_id: string;
  exam_id: string;
  url: string;
}

export interface ExamDetail extends Exam {
  questions: Question[];
}
