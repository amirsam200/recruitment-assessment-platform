export type QuestionBankDifficulty = "EASY" | "MEDIUM" | "HARD";

export type QuestionBankOption = {
  id: string;
  text: string;
  image_url: string | null;
  display_order: number;
  is_correct: boolean;
};

export type QuestionBankItem = {
  id: string;
  text: string;
  image_url: string | null;
  score: string;
  category_id: string | null;
  difficulty: QuestionBankDifficulty;
  question_type: "SINGLE_CHOICE";
  skill: string | null;
  is_active: boolean;
  options: QuestionBankOption[];
};

export type QuestionBankItemCreate = {
  text: string;
  image_url?: string | null;
  score: number;
  options: {
    text: string;
    image_url?: string | null;
    display_order: number;
  }[];
  correct_option_index: number;
  category_id?: string | null;
  difficulty: QuestionBankDifficulty;
  question_type: "SINGLE_CHOICE";
  skill?: string | null;
};

export type QuestionBankItemUpdate = Partial<QuestionBankItemCreate>;

export type QuestionCategory = {
  id: string;
  name: string;
  slug: string;
  parent_id: string | null;
  is_active: boolean;
};

export type QuestionCategoryCreate = {
  name: string;
  slug: string;
  parent_id?: string | null;
};

export type QuestionBankBulkSaveResponse = {
  saved_count: number;
  items: QuestionBankItem[];
};

export type QuestionBankUsage = {
  exam_id: string;
  exam_title: string;
  exam_status: "CREATED" | "PUBLISHED" | "CANCELLED";
  first_added_at: string;
  question_count: number;
};

// Spec 11: question author agent (extra beyond the MVP, behind AI_QUESTION_AGENT_ENABLED)
export type HRFeatures = {
  question_agent: boolean;
};

export type KnowledgeDocument = {
  id: string;
  title: string;
  source_type: "TEXT" | "MARKDOWN";
  char_count: number;
  chunk_count: number;
  is_active: boolean;
  is_sample: boolean;
  created_at: string;
};

export type QuestionSuggestionSource = {
  id: string;
  document_title: string;
  excerpt: string;
};

export type QuestionSuggestionStatus = "PENDING" | "ACCEPTED" | "REJECTED";

export type QuestionSuggestion = {
  id: string;
  batch_id: string;
  status: QuestionSuggestionStatus;
  text: string;
  options: string[];
  correct_option_index: number;
  rationale_fa: string;
  grounded: boolean;
  sources: QuestionSuggestionSource[];
  critique_fa: string | null;
  difficulty: QuestionBankDifficulty;
  skill: string | null;
  category_id: string | null;
  bank_item_id: string | null;
  model: string;
  created_at: string;
  decided_at: string | null;
};

export type QuestionAuthorStepKind = "retrieve" | "generate" | "validate" | "critique" | "regenerate" | "done";

export type QuestionSuggestRequest = {
  brief: string;
  skill?: string | null;
  category_id?: string | null;
  difficulty: QuestionBankDifficulty;
  count: number;
};

export type QuestionSuggestResponse = {
  status: "ok" | "unavailable";
  message_fa?: string;
  batch_id: string | null;
  grounded: boolean;
  model: string | null;
  steps: { kind: QuestionAuthorStepKind; text_fa: string }[];
  suggestions: QuestionSuggestion[];
  dropped: { reason_fa: string }[];
};

export type QuestionSuggestionAccept = {
  score: number;
  text?: string;
  options?: string[];
  correct_option_index?: number;
  category_id?: string | null;
  difficulty?: QuestionBankDifficulty;
  skill?: string | null;
};

export type QuestionSuggestionAcceptResponse = {
  suggestion: QuestionSuggestion;
  bank_item: QuestionBankItem;
};
