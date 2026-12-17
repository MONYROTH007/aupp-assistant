import type {
  AdminDocument,
  Analytics,
  DocumentChunk,
  FeedbackItem,
  IngestionLog,
  IngestionStarted,
} from "../types/admin";
import type { TokenResponse, User } from "../types/auth";
import type { FeedbackRating, FeedbackReason, Source } from "../types/chat";

export const API_URL = (import.meta.env.VITE_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export const MAX_QUESTION_LENGTH = 1000;

const NETWORK_ERROR = "Could not reach the assistant. Check your internet connection and try again.";
const CUT_OFF_ERROR = "The answer was cut off before it finished. Please try again.";
const GENERIC_ERROR = "Something went wrong. Please try again.";

/** An error whose message can be shown to the user as it is. */
export class ApiError extends Error {
  constructor(
    message: string,
    public status = 0,
  ) {
    super(message);
  }
}

// The login token, set by AuthContext. Sent with every request while logged in.
let authToken: string | null = null;

export function setAuthToken(token: string | null): void {
  authToken = token;
}

function authHeaders(): Record<string, string> {
  return authToken ? { Authorization: `Bearer ${authToken}` } : {};
}

/** Source URLs of uploaded PDFs are paths on this API ("/api/documents/.../file"). */
export function absoluteUrl(url: string): string {
  return url.startsWith("/") ? `${API_URL}${url}` : url;
}

/** One request to the API. Throws ApiError with a plain-English message if it fails. */
async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers: {
        ...(options.body && !(options.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
        ...authHeaders(),
        ...options.headers,
      },
    });
  } catch {
    throw new ApiError(NETWORK_ERROR);
  }
  if (!response.ok) throw new ApiError(await readErrorMessage(response), response.status);
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

function post<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, { method: "POST", body: JSON.stringify(body) });
}

// ---------- Health ----------

/** "starting": the API is restoring its index after a restart and answers chat with 503. */
export type HealthStatus = "ok" | "starting" | "indexing" | "degraded";

/**
 * The API's state, or null if it gave no usable answer in time: on Render's
 * free plan it is then asleep or waking up (the request hangs, or gets a 502).
 */
export async function getHealthStatus(timeoutMs: number): Promise<HealthStatus | null> {
  try {
    const response = await fetch(`${API_URL}/api/health`, { signal: AbortSignal.timeout(timeoutMs) });
    if (response.status === 503) return "degraded"; // awake, but the database or index failed
    if (!response.ok) return null;
    return ((await response.json()) as { status: HealthStatus }).status;
  } catch {
    return null;
  }
}

// ---------- Chat ----------

export interface StreamHandlers {
  onSession: (sessionId: string) => void;
  onToken: (token: string) => void;
  onSources: (sources: Source[]) => void;
  /** Only after small talk or a refusal: three questions to offer. */
  onSuggestions: (questions: string[]) => void;
  /** `intent` is set for replies made without the LLM (small talk, questions about the assistant). */
  onDone: (messageId: string, intent: string | null) => void;
}

/**
 * Ask a question and receive the answer as server-sent events.
 *
 * EventSource can only send GET requests, so this uses fetch with POST and
 * reads the response body as a stream. Events are separated by a blank line;
 * each has an "event:" line and a "data:" line of JSON.
 * Throws ApiError if the request fails, the server sends an error event, or
 * the stream ends without a "done" event.
 */
export async function streamChat(
  message: string,
  sessionId: string | null,
  handlers: StreamHandlers,
  signal: AbortSignal,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}/api/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ message, session_id: sessionId }),
      signal,
    });
  } catch (error) {
    if (signal.aborted) throw error;
    throw new ApiError(NETWORK_ERROR);
  }
  if (!response.ok || !response.body) {
    throw new ApiError(await readErrorMessage(response), response.status);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finished = false;

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      // A network chunk can hold several events, or only part of one:
      // handle every complete event and keep the rest for the next chunk.
      let end: number;
      while ((end = buffer.indexOf("\n\n")) !== -1) {
        const { event, data } = parseEvent(buffer.slice(0, end));
        buffer = buffer.slice(end + 2);
        if (event === "session") handlers.onSession(data.session_id);
        else if (event === "token") handlers.onToken(data.token);
        else if (event === "sources") handlers.onSources(data.sources);
        else if (event === "suggestions") handlers.onSuggestions(data.suggestions);
        else if (event === "done") {
          handlers.onDone(data.message_id, data.intent ?? null);
          finished = true;
        } else if (event === "error") throw new ApiError(data.message);
      }
    }
  } catch (error) {
    if (error instanceof ApiError || signal.aborted) throw error;
    throw new ApiError(CUT_OFF_ERROR);
  }
  if (!finished) throw new ApiError(CUT_OFF_ERROR);
}

function parseEvent(raw: string): { event: string; data: any } {
  let event = "";
  let data = "";
  for (const line of raw.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data += line.slice(5).trim();
  }
  return { event, data: data ? JSON.parse(data) : {} };
}

export function sendFeedback(
  chatMessageId: string,
  rating: FeedbackRating,
  reason: FeedbackReason | null = null,
  comment = "",
): Promise<void> {
  return post("/api/feedback", { chat_message_id: chatMessageId, rating, reason, comment });
}

// ---------- Auth ----------

export const login = (email: string, password: string) =>
  post<TokenResponse>("/api/auth/login", { email, password });

export const getMe = () => request<User>("/api/auth/me");

// ---------- Admin ----------

export const listDocuments = () => request<AdminDocument[]>("/api/documents");

export const listIngestionLogs = () => request<IngestionLog[]>("/api/documents/logs");

export const getDocumentChunks = (documentId: string) =>
  request<DocumentChunk[]>(`/api/documents/${documentId}/chunks`);

/** Re-index these documents, or every seed source if no ids are given. */
export const refreshDocuments = (documentIds?: string[]) =>
  post<IngestionStarted>("/api/documents/refresh", { document_ids: documentIds ?? null });

export function uploadPdf(file: File, title: string): Promise<IngestionStarted> {
  const form = new FormData();
  form.append("file", file);
  if (title.trim()) form.append("title", title.trim());
  return request<IngestionStarted>("/api/documents/upload", { method: "POST", body: form });
}

/**
 * Upload an FAQ list exported from the AUPP Student Portal as CSV. The same title
 * replaces that FAQ. `sourceUrl` is the portal list that answers cite.
 */
export function uploadFaq(file: File, title: string, sourceUrl: string): Promise<IngestionStarted> {
  const form = new FormData();
  form.append("file", file);
  form.append("title", title.trim());
  form.append("source_url", sourceUrl.trim());
  return request<IngestionStarted>("/api/documents/upload-faq", { method: "POST", body: form });
}

export const deleteDocument = (documentId: string) =>
  request<void>(`/api/documents/${documentId}`, { method: "DELETE" });

export const getAnalytics = () => request<Analytics>("/api/admin/analytics");

export const listFeedback = () => request<FeedbackItem[]>("/api/admin/feedback");

/** FastAPI errors are {"detail": "text"}, or a list of problems for invalid input. */
async function readErrorMessage(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail) && body.detail[0]?.msg) {
      const problem = body.detail[0];
      const field = problem.loc?.[problem.loc.length - 1];
      const text = String(problem.msg).replace(/^Value error, /, "");
      return field && field !== "body" ? `${fieldName(field)}: ${text}` : text;
    }
  } catch {
    // Not JSON: fall through to the generic message.
  }
  return GENERIC_ERROR;
}

function fieldName(field: string): string {
  const names: Record<string, string> = { email: "Email", password: "Password", full_name: "Name", message: "Question" };
  return names[field] ?? field;
}