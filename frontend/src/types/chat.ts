/** One retrieved chunk. sources[0] is the chunk the answer cites as [1], and so on. */
export interface Source {
  title: string;
  url: string;
  page_number: number | null;
  section_title: string | null;
  /** "webpage", "pdf" or "faq"; missing in answers saved before 17 Dec 2026. */
  document_type?: string | null;
}

export type FeedbackRating = "helpful" | "not_helpful";
export type FeedbackReason = "incorrect" | "missing" | "unclear" | "other";

export interface UserMessage {
  id: string; // made in the browser, only used as a React key
  role: "user";
  content: string;
  // When it was sent (ISO 8601), shown on hover. Missing in chats saved before 16 Dec 2026.
  sentAt?: string;
}

export interface AssistantMessage {
  id: string; // made in the browser, only used as a React key
  role: "assistant";
  question: string; // kept so a failed answer can be retried
  content: string;
  sources: Source[];
  status: "streaming" | "done" | "error";
  error?: string;
  messageId?: string; // the server's id, needed to send feedback
  suggestions?: string[]; // after small talk or a refusal: questions to offer
  intent?: string | null; // set for fixed replies (small talk, about the assistant): nothing to rate
}

export type Message = UserMessage | AssistantMessage;

