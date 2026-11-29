export type CEFRLevel = "A1" | "A2" | "B1" | "B2" | "C1" | "C2";

export type SessionMode =
  | "early_exit_1m"
  | "express_5m"
  | "standard_10m"
  | "immersion_20m_plus";

export type ExerciseType =
  | "contextual_choice"
  | "sentence_bridge"
  | "listening_cloze"
  | "guided_rewrite"
  | "active_recall_typing";

export interface UserProfile {
  id: string;
  email: string;
  display_name: string;
  native_lang: string;
  daily_goal_minutes: number;
  created_at: string;
}

export interface SkillVector {
  listening: number;
  speaking: number;
  writing: number;
  grammar: number;
  lexical_range: number;
  cefr_level: CEFRLevel;
  weekly_history: Record<string, unknown>[];
  updated_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: "bearer";
  user: UserProfile;
  skill_vector: SkillVector;
}

export interface TripleMasterySummary {
  total_items: number;
  due_now_count: number;
  fully_mastered_count: number;
  pending_spoken_verification: number;
  pending_written_verification: number;
}

export interface DashboardResponse {
  user: UserProfile;
  skill_vector: SkillVector;
  active_streak_days: number;
  pending_errors_count: number;
  needs_placement_test: boolean;
  triple_mastery: TripleMasterySummary;
}

export interface PlannedItem {
  item_key: string;
  zone: "consolidated" | "friction_i_plus_1";
  target_modality: "passive" | "written" | "spoken";
  prompt_en: string;
  explanation_es: string;
  cefr_level: CEFRLevel;
}

export interface SessionBlock {
  block_order: number;
  block_type:
    | "error_rescue"
    | "curriculum_input"
    | "live_conversation"
    | "focused_writing"
    | "consolidation_sprint";
  title_es: string;
  allocated_seconds: number;
  target_skill: string;
  items: PlannedItem[];
  node_slug?: string | null;
  conversational_mode?:
    | "roleplay_3_missions"
    | "shadow_fluency"
    | "connector_shadowing"
    | null;
  missions_es: string[];
  writing_prompt_en?: string | null;
}

export interface CognitiveMix {
  consolidated_ratio: number;
  friction_i_plus_1_ratio: number;
  consolidated_items_count: number;
  friction_items_count: number;
}

export interface SessionPlanResponse {
  session_mode: SessionMode;
  requested_minutes: number;
  total_allocated_seconds: number;
  cefr_target: CEFRLevel;
  weakest_skill_focus: string;
  early_exit_1m_available: boolean;
  generated_in_zero_ms_mode: boolean;
  cognitive_mix: CognitiveMix;
  blocks: SessionBlock[];
}

export interface GlossaryEntry {
  lexeme: string;
  meaning_es: string;
  example_en: string;
  example_es?: string;
  tts_sha256: string;
}

export interface CurriculumExercise {
  item_id: string;
  exercise_type: ExerciseType;
  prompt_es: string;
  prompt_en: string;
  sentence_es?: string;
  target_lexeme: string;
  grammar_tag: string;
  explanation_es: string;
  tts_text: string;
  tts_sha256: string;
  canonical_answer: string;
  accepted_answers: string[];
  options?: string[] | null;
  correct_index?: number | null;
  clause_a?: string | null;
  clause_b?: string | null;
  masked_sentence_en?: string | null;
  source_sentence?: string | null;
}

export interface CurriculumNode {
  node_slug: string;
  cefr_level: CEFRLevel;
  skill_focus: "listening" | "speaking" | "writing" | "grammar" | "lexical_range";
  order_index: number;
  domain: string;
  title: string;
  summary_es: string;
  glossary: GlossaryEntry[];
  grammar_notes_es: string[];
  missions_es: string[];
  writing_prompt_en: string;
  exercises: CurriculumExercise[];
}

export interface NodeSummary {
  id: string;
  node_slug: string;
  cefr_level: CEFRLevel;
  skill_focus: string;
  order_index: number;
  domain: string;
  title: string;
  summary_es: string;
  exercise_count: number;
}

export interface NodeDetailResponse {
  id: string;
  node: CurriculumNode;
}

export interface SubmitItemResponse {
  is_correct: boolean;
  item_id: string;
  exercise_type: ExerciseType;
  canonical_answer: string;
  explanation_es: string;
  target_lexeme: string;
  grammar_tag: string;
  verified_modality: "passive" | "written";
  srs_state: string;
  stability: number;
  scheduled_days: number;
  passive_recognized: boolean;
  written_verified: boolean;
  spoken_verified: boolean;
  error_logged: boolean;
  error_occurrences: number;
  skill_vector: SkillVector;
}

// --- Phase 3: CAT Adaptive Placement ---
export interface CATItem {
  item_id: string;
  node_slug: string;
  cefr_level: CEFRLevel;
  skill_axis: "listening" | "grammar" | "lexical_range" | "writing" | "speaking";
  difficulty_score: number;
  exercise_type: string;
  prompt_es: string;
  prompt_en: string;
  options?: string[] | null;
  masked_sentence_en?: string | null;
  tts_sha256: string;
  tts_text: string;
}

export interface CATTraceEntry {
  item_id: string;
  skill_axis: "listening" | "grammar" | "lexical_range" | "writing" | "speaking";
  item_difficulty: number;
  is_correct: boolean;
  response_time_ms: number;
  resulting_difficulty: number;
}

export interface CATStartResponse {
  phase: "interactive";
  step_index: number;
  total_interactive_items: number;
  current_difficulty: number;
  confidence_radius: number;
  next_item: CATItem;
}

export interface CATStepResponse {
  phase: "interactive" | "oral_interview";
  is_correct: boolean;
  canonical_answer: string;
  step_index: number;
  total_interactive_items: number;
  current_difficulty: number;
  confidence_radius: number;
  trace: CATTraceEntry[];
  next_item?: CATItem | null;
  oral_prompt_en?: string | null;
  oral_system_instruction?: string | null;
}

export interface SkillAsymmetry {
  strongest_axis: string;
  strongest_score: number;
  strongest_cefr: CEFRLevel;
  weakest_axis: string;
  weakest_score: number;
  weakest_cefr: CEFRLevel;
  delta_points: number;
  recommendation_es: string;
}

export interface CATFinalizeResponse {
  cefr_level: CEFRLevel;
  skill_vector: SkillVector;
  asymmetries: SkillAsymmetry[];
  surpassed_nodes_marked: number;
  encouraging_summary_es: string;
}

// --- Phase 3: 3-Layer Writing Studio ---
export interface WritingRubric {
  cohesion: number;
  lexical_richness: number;
  grammatical_accuracy: number;
  naturalness: number;
}

export interface HighValueExpression {
  lexeme: string;
  context_example_en: string;
  meaning_es: string;
}

export interface DetectedWritingError {
  raw_fragment: string;
  corrected_fragment: string;
  grammar_tag: string;
  explanation_es: string;
}

export interface WritingEvaluation {
  direct_fix: string;
  native_rewrite: string;
  c1_upgrade: string;
  rubric: WritingRubric;
  coach_summary_es: string;
  detected_errors: DetectedWritingError[];
  high_value_expressions: HighValueExpression[];
}

export interface EvaluateWritingResponse {
  submission_id: string;
  evaluation: WritingEvaluation;
  inserted_srs_keys: string[];
  skill_vector: SkillVector;
}

// --- Phase 3: Gemini Ultra Bridge ---
export interface ExportPromptResponse {
  cefr_level: CEFRLevel;
  target_lexemes: string[];
  watched_errors_count: number;
  mega_prompt: string;
}

export interface ImportReportResponse {
  session_log_id: string;
  report: {
    protocol: string;
    practice_minutes: number;
    verified_spoken_lexemes: string[];
    verified_written_lexemes: string[];
    resolved_grammar_tags: string[];
    fluency_rating_0_to_100: number;
    summary_es: string;
  };
  verified_items_count: number;
  resolved_errors_count: number;
  before_vector: Record<string, number | string>;
  after_vector: SkillVector;
}
