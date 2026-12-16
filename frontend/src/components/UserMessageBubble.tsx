import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { MAX_QUESTION_LENGTH } from "../services/api";
import type { UserMessage } from "../types/chat";

interface Props {
  message: UserMessage;
  /** Only the latest question can be edited, and not while an answer is arriving. */
  canEdit: boolean;
  onEdit: (messageId: string, question: string) => void;
}

// Icon buttons: 28px square, so they are easy to hit on a phone.
const ACTION =
  "inline-flex size-7 items-center justify-center rounded-md hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-2 focus-visible:outline-blue-600 dark:hover:bg-slate-800 dark:hover:text-slate-100";

/**
 * One of the visitor's questions. On its left, shown while the pointer is over
 * the message (a tap on phones) or a button has keyboard focus: the time it
 * was sent, Copy, and Edit (latest question only).
 */
export default function UserMessageBubble({ message, canEdit, onEdit }: Props) {
  const [editing, setEditing] = useState(false);

  if (editing) {
    return (
      <EditForm
        initial={message.content}
        onCancel={() => setEditing(false)}
        onSave={(question) => {
          setEditing(false);
          onEdit(message.id, question);
        }}
      />
    );
  }

  return (
    // Row reversed: the question comes first for screen readers, but the
    // time and buttons sit on its left, level with its last line.
    <div className="group flex flex-row-reverse items-end gap-1">
      <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-sm bg-blue-900 px-4 py-2.5 text-white dark:bg-blue-700">
        <span className="sr-only">You: </span>
        {message.content}
      </div>
      <div className="flex shrink-0 items-center gap-0.5 text-xs text-slate-500 opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100 dark:text-slate-400">
        {message.sentAt && <SentTime sentAt={message.sentAt} />}
        <CopyButton text={message.content} />
        {canEdit && (
          <button
            type="button"
            onClick={() => setEditing(true)}
            className={ACTION}
            aria-label="Edit your question"
            title="Edit"
          >
            <Icon path={PENCIL} />
          </button>
        )}
      </div>
    </div>
  );
}

/** The question in a text box. Enter saves and asks again; Escape cancels. */
function EditForm({
  initial,
  onSave,
  onCancel,
}: {
  initial: string;
  onSave: (question: string) => void;
  onCancel: () => void;
}) {
  const [text, setText] = useState(initial);
  const boxRef = useRef<HTMLTextAreaElement>(null);
  const question = text.trim();
  const canSave = question.length > 0 && question.length <= MAX_QUESTION_LENGTH;

  // Start with the cursor at the end of the text.
  useEffect(() => {
    const box = boxRef.current;
    box?.focus();
    box?.setSelectionRange(box.value.length, box.value.length);
  }, []);

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (canSave) onSave(question);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    } else if (event.key === "Escape") {
      onCancel();
    }
  }

  return (
    <form onSubmit={submit} className="ml-auto w-full max-w-[85%]">
      <label htmlFor="edit-question" className="sr-only">
        Edit your question
      </label>
      <textarea
        id="edit-question"
        ref={boxRef}
        rows={2}
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={handleKeyDown}
        maxLength={MAX_QUESTION_LENGTH}
        className="block max-h-60 w-full resize-y rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-base focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/30 dark:border-slate-700 dark:bg-slate-900"
      />
      <div className="mt-2 flex items-center justify-end gap-2">
        <span className="mr-auto text-xs text-slate-500 dark:text-slate-400">
          Enter to send, Esc to cancel · {text.length}/{MAX_QUESTION_LENGTH}
        </span>
        <button
          type="button"
          onClick={onCancel}
          className="rounded-md border border-slate-300 px-3 py-1 text-sm hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
        >
          Cancel
        </button>
        <button
          type="submit"
          disabled={!canSave}
          className="rounded-md bg-blue-900 px-3 py-1 text-sm font-medium text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-40 dark:bg-blue-600 dark:hover:bg-blue-500"
        >
          Send
        </button>
      </div>
    </form>
  );
}

/** Copies the question; says "Copied" (or that it failed) for 2 seconds. */
function CopyButton({ text }: { text: string }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");

  useEffect(() => {
    if (state === "idle") return;
    const timer = setTimeout(() => setState("idle"), 2000);
    return () => clearTimeout(timer);
  }, [state]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setState("copied");
    } catch {
      // The clipboard needs https (or localhost) and the browser's permission.
      setState("failed");
    }
  }

  const tooltip = state === "copied" ? "Copied" : state === "failed" ? "Couldn't copy" : "Copy";
  return (
    <>
      <button type="button" onClick={copy} className={ACTION} aria-label="Copy your question" title={tooltip}>
        <Icon path={state === "copied" ? CHECK : state === "failed" ? CROSS : COPY} />
      </button>
      {/* Screen readers hear the result; on screen the icon changes. */}
      <span className="sr-only" aria-live="polite">
        {state === "copied" ? "Copied" : state === "failed" ? "Couldn't copy" : ""}
      </span>
    </>
  );
}

// 24x24 outline icons, drawn with the text colour.
const COPY = "M9 9h10a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V10a1 1 0 0 1 1-1Z M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1";
const PENCIL = "M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z M15 5l4 4";
const CHECK = "M5 12.5l4.5 4.5L19 7";
const CROSS = "M6 6l12 12 M18 6 6 18";

function Icon({ path }: { path: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      className="size-4"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={path} />
    </svg>
  );
}

/** The time a question was sent. Earlier days also show the date, since a tab can stay open overnight. */
function SentTime({ sentAt }: { sentAt: string }) {
  const sent = new Date(sentAt);
  const isToday = sent.toDateString() === new Date().toDateString();
  const time = sent.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  const label = isToday ? time : `${sent.toLocaleDateString([], { day: "numeric", month: "short" })}, ${time}`;
  return (
    <time dateTime={sentAt} title={sent.toLocaleString()} className="px-1.5 whitespace-nowrap">
      <span className="sr-only">Sent </span>
      {label}
    </time>
  );
}
