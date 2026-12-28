import { useEffect, useRef, useState } from "react";

import ChatInput from "../components/ChatInput";
import MessageBubble from "../components/MessageBubble";
import SuggestedQuestions from "../components/SuggestedQuestions";
import { ApiError, streamChat } from "../services/api";
import { waitUntilAwake } from "../services/wakeUp";
import type { AssistantMessage, Message } from "../types/chat";

// The current conversation is kept in this browser tab (sessionStorage), so it
// survives a reload or a visit to another page, and is gone when the tab is
// closed. Nothing is kept after that, which matters on shared campus computers.
const STORAGE_KEY = "aupp-chat";
const CUT_OFF_ERROR = "The answer was cut off before it finished. Please try again.";
// The server sleeps after about 15 idle minutes, so after 5 minutes without a
// sign of life it is checked again before the next question.
const RECENTLY_AWAKE_MS = 5 * 60_000;

interface SavedChat {
  sessionId: string | null;
  messages: Message[];
}

export default function ChatPage() {
  const [saved] = useState(loadChat);
  const [messages, setMessages] = useState<Message[]>(saved.messages);
  const [sessionId, setSessionId] = useState<string | null>(saved.sessionId);
  const [isStreaming, setIsStreaming] = useState(false);
  // Lets "New chat" stop an answer that is still arriving.
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  // Shows the "Waking up" notice while the server wakes from sleep.
  const [isWaking, setIsWaking] = useState(false);
  const wakeRef = useRef<Promise<void> | null>(null); // the wake-up check in progress, if any
  const lastAwakeRef = useRef(0); // when the server last answered

  /** Resolves when the server can answer. One check at a time; skipped if it answered recently. */
  function ensureAwake(): Promise<void> {
    if (Date.now() - lastAwakeRef.current < RECENTLY_AWAKE_MS) return Promise.resolve();
    if (!wakeRef.current) {
      wakeRef.current = waitUntilAwake(setIsWaking).then(() => {
        lastAwakeRef.current = Date.now();
        wakeRef.current = null;
      });
    }
    return wakeRef.current;
  }

  // Start waking the server as soon as the page opens, before the first question.
  useEffect(() => {
    ensureAwake();
  }, []);

  useEffect(() => {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ sessionId, messages } satisfies SavedChat));
  }, [sessionId, messages]);

  // Keep the newest text in view while the answer streams in.
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  // Stop any answer still arriving when the user leaves the page.
  useEffect(() => () => abortRef.current?.abort(), []);

  function updateAssistant(id: string, change: (message: AssistantMessage) => Partial<AssistantMessage>) {
    setMessages((current) =>
      current.map((message) =>
        message.id === id && message.role === "assistant" ? { ...message, ...change(message) } : message,
      ),
    );
  }

  /** `session`: the server conversation to continue (null starts a new one). */
  async function ask(question: string, session: string | null = sessionId) {
    const assistantId = crypto.randomUUID();
    setMessages((current) => [
      ...current,
      { id: assistantId, role: "assistant", question, content: "", sources: [], status: "streaming" },
    ]);
    setIsStreaming(true);
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      // A question asked while the server wakes up waits here (the answer shows
      // the typing dots, the notice says why), then is sent by itself.
      await ensureAwake();
      if (controller.signal.aborted) return; // "New chat" was pressed while waiting
      await streamChat(
        question,
        session,
        {
          onSession: setSessionId,
          onToken: (token) => updateAssistant(assistantId, (message) => ({ content: message.content + token })),
          onSources: (sources) => updateAssistant(assistantId, () => ({ sources })),
          onSuggestions: (suggestions) => updateAssistant(assistantId, () => ({ suggestions })),
          onDone: (messageId, intent) => {
            lastAwakeRef.current = Date.now();
            updateAssistant(assistantId, () => ({ status: "done", messageId, intent }));
          },
        },
        controller.signal,
      );
    } catch (error) {
      if (controller.signal.aborted) return; // "New chat" was pressed: nothing to show
      updateAssistant(assistantId, () => ({
        status: "error",
        error: error instanceof ApiError ? error.message : "Something went wrong. Please try again.",
      }));
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
        setIsStreaming(false);
      }
    }
  }

  function send(question: string, session: string | null = sessionId) {
    setMessages((current) => [
      ...current,
      { id: crypto.randomUUID(), role: "user", content: question, sentAt: new Date().toISOString() },
    ]);
    ask(question, session);
  }

  /**
   * Replace the latest question (and its answer) with the edited one, and ask it.
   * The server keeps the earlier version in the conversation it remembers, so
   * the edited first question starts a new conversation: then nothing old is
   * left in what the assistant sees.
   */
  function editQuestion(messageId: string, question: string) {
    const index = messages.findIndex((message) => message.id === messageId);
    if (index === -1 || isStreaming) return;
    const isFirstQuestion = !messages.slice(0, index).some((message) => message.role === "user");
    setMessages((current) => current.slice(0, index));
    send(question, isFirstQuestion ? null : sessionId);
  }

  // Only the latest question can be edited.
  const latestQuestionId = messages.filter((message) => message.role === "user").at(-1)?.id;

  /** Ask the failed question again, replacing the failed answer (the question bubble stays). */
  function retry(assistantId: string) {
    const failed = messages.find((message) => message.id === assistantId);
    if (!failed || failed.role !== "assistant") return;
    setMessages((current) => current.filter((message) => message.id !== assistantId));
    ask(failed.question);
  }

  function newChat() {
    abortRef.current?.abort();
    abortRef.current = null;
    setIsStreaming(false);
    setMessages([]);
    setSessionId(null);
  }

  return (
    <main className="flex min-h-0 flex-1 flex-col">
      <div className="relative min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-3xl px-4 py-6">
          {messages.length === 0 ? (
            <div className="space-y-6">
              <div>
                <h1 className="text-2xl font-semibold">Ask about AUPP</h1>
                <p className="mt-2 text-slate-600 dark:text-slate-400">
                  Answers about AUPP come only from official American University of Phnom Penh web pages and documents, with their
                  sources. Admissions, programs, tuition, scholarships, the academic calendar and student policies.
                </p>
              </div>
              <SuggestedQuestions onPick={send} disabled={isStreaming} />
            </div>
          ) : (
            <div role="log" aria-label="Conversation" aria-busy={isStreaming} className="space-y-4">
              {messages.map((message) => (
                <MessageBubble
                  key={message.id}
                  message={message}
                  onRetry={retry}
                  retryDisabled={isStreaming}
                  canEdit={!isStreaming && message.id === latestQuestionId}
                  onEdit={editQuestion}
                  onAsk={send}
                />
              ))}
            </div>
          )}
          <div ref={bottomRef} />
        </div>
      </div>

      <div className="border-t border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-950">
        <div className="mx-auto w-full max-w-3xl px-4 py-3">
          {isWaking && (
            <p
              role="status"
              className="mb-2 rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-800 dark:bg-amber-950 dark:text-amber-300"
            >
              Waking up the assistant. This can take a minute or two…
            </p>
          )}
          {messages.length > 0 && (
            <div className="mb-2">
              <button
                type="button"
                onClick={newChat}
                className="rounded-md border border-slate-300 px-3 py-1 text-sm hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                + New chat
              </button>
            </div>
          )}
          <ChatInput onSend={send} disabled={isStreaming} />
        </div>
      </div>
    </main>
  );
}

/** The conversation saved in this tab, if any. An answer that was still
 * arriving when the page was left is shown as cut off, with "Try again". */
function loadChat(): SavedChat {
  try {
    const saved = JSON.parse(sessionStorage.getItem(STORAGE_KEY) ?? "null") as SavedChat | null;
    if (!saved || !Array.isArray(saved.messages)) return { sessionId: null, messages: [] };
    return {
      sessionId: saved.sessionId ?? null,
      messages: saved.messages.map((message) =>
        message.role === "assistant" && message.status === "streaming"
          ? { ...message, status: "error", error: CUT_OFF_ERROR }
          : message,
      ),
    };
  } catch {
    return { sessionId: null, messages: [] };
  }
}
