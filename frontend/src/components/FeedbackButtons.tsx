import { useState, type FormEvent } from "react";

import { ApiError, sendFeedback } from "../services/api";
import type { FeedbackRating, FeedbackReason } from "../types/chat";

const REASONS: { value: FeedbackReason; label: string }[] = [
  { value: "incorrect", label: "Incorrect" },
  { value: "missing", label: "Missing information" },
  { value: "unclear", label: "Unclear" },
  { value: "other", label: "Other" },
];

type Step = "choose" | "reason" | "sending" | "sent";

/** Thumbs up sends straight away; thumbs down first asks for an optional reason and comment. */
export default function FeedbackButtons({ messageId }: { messageId: string }) {
  const [step, setStep] = useState<Step>("choose");
  const [rating, setRating] = useState<FeedbackRating | null>(null);
  const [reason, setReason] = useState<FeedbackReason | null>(null);
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit(chosen: FeedbackRating, chosenReason: FeedbackReason | null, text: string) {
    setStep("sending");
    setError(null);
    try {
      await sendFeedback(messageId, chosen, chosenReason, text);
      setStep("sent");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not send your feedback.");
      setStep(chosen === "not_helpful" ? "reason" : "choose");
    }
  }

  function pick(chosen: FeedbackRating) {
    setRating(chosen);
    if (chosen === "helpful") submit("helpful", null, "");
    else setStep("reason");
  }

  function submitReason(event: FormEvent) {
    event.preventDefault();
    submit("not_helpful", reason, comment);
  }

  if (step === "sent") {
    return <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">Thanks for your feedback.</p>;
  }

  const thumbClass = (value: FeedbackRating) =>
    `rounded-md p-1.5 text-base hover:bg-slate-100 disabled:opacity-50 dark:hover:bg-slate-800 ${
      rating === value ? "bg-slate-100 dark:bg-slate-800" : ""
    }`;

  return (
    <div className="mt-2">
      <div className="flex items-center gap-1">
        <span className="mr-1 text-xs text-slate-500 dark:text-slate-400">Was this helpful?</span>
        <button
          type="button"
          onClick={() => pick("helpful")}
          disabled={step === "sending"}
          aria-label="Helpful"
          aria-pressed={rating === "helpful"}
          className={thumbClass("helpful")}
        >
          <span aria-hidden="true">👍</span>
        </button>
        <button
          type="button"
          onClick={() => pick("not_helpful")}
          disabled={step === "sending"}
          aria-label="Not helpful"
          aria-pressed={rating === "not_helpful"}
          className={thumbClass("not_helpful")}
        >
          <span aria-hidden="true">👎</span>
        </button>
      </div>

      {(step === "reason" || (step === "sending" && rating === "not_helpful")) && (
        <form
          onSubmit={submitReason}
          className="mt-2 space-y-2 rounded-lg border border-slate-200 p-3 dark:border-slate-700"
        >
          <fieldset>
            <legend className="mb-1 text-xs font-medium">What was wrong? (optional)</legend>
            <div className="flex flex-wrap gap-x-4 gap-y-1">
              {REASONS.map((option) => (
                <label key={option.value} className="flex items-center gap-1.5 text-sm">
                  <input
                    type="radio"
                    name={`reason-${messageId}`}
                    value={option.value}
                    checked={reason === option.value}
                    onChange={() => setReason(option.value)}
                  />
                  {option.label}
                </label>
              ))}
            </div>
          </fieldset>
          <div>
            <label htmlFor={`comment-${messageId}`} className="mb-1 block text-xs font-medium">
              Comment (optional)
            </label>
            <textarea
              id={`comment-${messageId}`}
              rows={2}
              maxLength={1000}
              value={comment}
              onChange={(event) => setComment(event.target.value)}
              className="block w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-900"
            />
          </div>
          <button
            type="submit"
            disabled={step === "sending"}
            className="rounded-md bg-blue-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-blue-800 disabled:opacity-50 dark:bg-blue-600 dark:hover:bg-blue-500"
          >
            {step === "sending" ? "Sending…" : "Send feedback"}
          </button>
        </form>
      )}

      {error && (
        <p role="alert" className="mt-1 text-xs text-red-700 dark:text-red-400">
          {error}
        </p>
      )}
    </div>
  );
}
