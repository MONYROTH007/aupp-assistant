import { useState } from "react";

import type { FeedbackItem } from "../../types/admin";
import type { FeedbackReason } from "../../types/chat";
import { formatTime } from "./DocumentsPanel";

const REASON_LABELS: Record<FeedbackReason, string> = {
  incorrect: "Incorrect",
  missing: "Missing information",
  unclear: "Unclear",
  other: "Other",
};

/** The latest ratings, each with the question and the answer it rated. */
export default function FeedbackList({ items }: { items: FeedbackItem[] }) {
  const [onlyNotHelpful, setOnlyNotHelpful] = useState(false);
  const shown = onlyNotHelpful ? items.filter((item) => item.rating === "not_helpful") : items;

  return (
    <section aria-labelledby="feedback-heading" className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <div className="mr-auto">
          <h3 id="feedback-heading" className="font-semibold">
            User feedback
          </h3>
          <p className="text-xs text-slate-500 dark:text-slate-400">The latest {items.length} ratings, newest first.</p>
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={onlyNotHelpful} onChange={(e) => setOnlyNotHelpful(e.target.checked)} />
          Only "not helpful"
        </label>
      </div>

      {shown.length === 0 ? (
        <p className="text-sm text-slate-500 dark:text-slate-400">No feedback yet.</p>
      ) : (
        <ul className="space-y-3">
          {shown.map((item) => (
            <li key={item.id} className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-800">
              <div className="mb-2 flex flex-wrap items-center gap-2">
                <span
                  className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                    item.rating === "helpful"
                      ? "bg-green-50 text-green-800 dark:bg-green-950 dark:text-green-300"
                      : "bg-red-50 text-red-800 dark:bg-red-950 dark:text-red-300"
                  }`}
                >
                  {item.rating === "helpful" ? "👍 Helpful" : "👎 Not helpful"}
                </span>
                {item.reason && <span className="text-xs text-slate-600 dark:text-slate-400">{REASON_LABELS[item.reason]}</span>}
                <span className="ml-auto text-xs text-slate-500 dark:text-slate-400">{formatTime(item.created_at)}</span>
              </div>
              {item.comment && <p className="mb-2 italic">“{item.comment}”</p>}
              <p>
                <span className="font-medium">Q: </span>
                {item.question ?? "(question not found)"}
              </p>
              <details className="mt-1">
                <summary className="cursor-pointer text-slate-600 dark:text-slate-400">Show the answer</summary>
                <p className="mt-1 whitespace-pre-wrap text-slate-700 dark:text-slate-300">{item.answer}</p>
              </details>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
