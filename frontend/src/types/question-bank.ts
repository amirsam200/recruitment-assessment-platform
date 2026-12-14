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
