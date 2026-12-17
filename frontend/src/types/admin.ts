import type { FeedbackRating, FeedbackReason } from "./chat";

export interface AdminDocument {
  id: string;
  title: string;
  source_url: string;
  document_type: "webpage" | "pdf" | "faq";
  status: "pending" | "indexed" | "failed";
  version: number;
  last_indexed_at: string | null;
  created_at: string;
  chunk_count: number;
  is_upload: boolean;
  last_message: string | null;
}

export interface DocumentChunk {
  chunk_index: number;
  section_title: string | null;
  page_number: number | null;
  content: string;
}

export interface IngestionLog {
  id: string;
  document_id: string;
  document_title: string;
  status: "running" | "success" | "failed";
  message: string | null;
  chunks_created: number;
  started_at: string;
  finished_at: string | null;
}

export interface IngestionStarted {
  message: string;
  document_ids: string[];
}

export interface Analytics {
  total_questions: number;
  total_answers: number;
  refusals: number;
  refusal_rate: number;
  helpful: number;
  not_helpful: number;
  helpful_ratio: number | null;
  questions_per_day: { day: string; questions: number }[];
  top_questions: { question: string; count: number }[];
}

export interface FeedbackItem {
  id: string;
  rating: FeedbackRating;
  reason: FeedbackReason | null;
  comment: string | null;
  created_at: string;
  question: string | null;
  answer: string;
}
