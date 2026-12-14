import { useEffect, useRef, useState } from "react";

import ChatInput from "../components/ChatInput";
import MessageBubble from "../components/MessageBubble";
import SuggestedQuestions from "../components/SuggestedQuestions";
import { ApiError, streamChat } from "../services/api";
import type { AssistantMessage, Message } from "../types/chat";

// The current conversation is kept in this browser tab (sessionStorage), so it
// survives a reload or a visit to another page, and is gone when the tab is
// closed. Nothing is kept after that, which matters on shared campus computers.
const STORAGE_KEY = "aupp-chat";
const CUT_OFF_ERROR = "The answer was cut off before it finished. Please try again.";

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

  async function ask(question: string) {
    const assistantId = crypto.randomUUID();
    setMessages((current) => [
      ...current,
      { id: assistantId, role: "assistant", question, content: "", sources: [], status: "streaming" },
    ]);
    setIsStreaming(true);
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      await streamChat(
        question,
        sessionId,
        {
          onSession: setSessionId,
          onToken: (token) => updateAssistant(assistantId, (message) => ({ content: message.content + token })),
          onSources: (sources) => updateAssistant(assistantId, () => ({ sources })),
          onDone: (messageId) => updateAssistant(assistantId, () => ({ status: "done", messageId })),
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

  function send(question: string) {
    setMessages((current) => [...current, { id: crypto.randomUUID(), role: "user", content: question }]);
    ask(question);
  }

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
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-3xl px-4 py-6">
          {messages.length === 0 ? (
            <div className="space-y-6">
              <div>
                <h1 className="text-2xl font-semibold">Ask about AUPP</h1>
                <p className="mt-2 text-slate-600 dark:text-slate-400">
                  Answers come only from official American University of Phnom Penh web pages and documents, with their
                  sources. Admissions, programs, tuition, scholarships, the academic calendar and student policies.
                </p>
              </div>
              <SuggestedQuestions onPick={send} disabled={isStreaming} />
            </div>
          ) : (
            <div role="log" aria-label="Conversation" aria-busy={isStreaming} className="space-y-4">
              {messages.map((message) => (
                <MessageBubble key={message.id} message={message} onRetry={retry} retryDisabled={isStreaming} />
              ))}
            </div>
          )}
          <div ref={bottomRef} />
        </div>
      </div>

      <div className="border-t border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-950">
        <div className="mx-auto w-full max-w-3xl px-4 pt-3">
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
