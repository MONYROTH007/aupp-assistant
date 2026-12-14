import { useState, type FormEvent, type KeyboardEvent } from "react";

import { MAX_QUESTION_LENGTH } from "../services/api";

interface Props {
  onSend: (question: string) => void;
  disabled: boolean;
}

export default function ChatInput({ onSend, disabled }: Props) {
  const [text, setText] = useState("");
  const question = text.trim();
  const canSend = !disabled && question.length > 0 && question.length <= MAX_QUESTION_LENGTH;

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!canSend) return;
    onSend(question);
    setText("");
  }

  // Enter sends; Shift+Enter starts a new line.
  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <form onSubmit={submit} className="flex items-end gap-2">
      <div className="flex-1">
        <label htmlFor="question" className="sr-only">
          Your question about AUPP
        </label>
        <textarea
          id="question"
          rows={1}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={handleKeyDown}
          maxLength={MAX_QUESTION_LENGTH}
          placeholder="Ask a question about AUPP…"
          aria-describedby="question-hint"
          className="block max-h-40 min-h-11 w-full resize-y rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-base focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/30 dark:border-slate-700 dark:bg-slate-900"
        />
        <p id="question-hint" className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          Enter to send, Shift+Enter for a new line · {text.length}/{MAX_QUESTION_LENGTH}
        </p>
      </div>
      <button
        type="submit"
        disabled={!canSend}
        className="mb-5 h-11 rounded-xl bg-blue-900 px-5 font-medium text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-40 dark:bg-blue-600 dark:hover:bg-blue-500"
      >
        Send
      </button>
    </form>
  );
}
