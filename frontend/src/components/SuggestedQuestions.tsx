// The six questions from the brief. backend/app/services/intents.py has the
// same list for small-talk replies: keep the two in step. "When does the next semester start?" stays
// correct over time: the backend works out the next semester from today's date.
const SUGGESTED_QUESTIONS = [
  "What are the bachelor's admission steps?",
  "How much is tuition per year?",
  "What scholarships does AUPP offer?",
  "When does the next semester start?",
  "Can international students apply?",
  "What programs does AUPP offer?",
];

interface Props {
  onPick: (question: string) => void;
  disabled: boolean;
  /** The questions to show; the six above by default (the start screen). */
  questions?: string[];
}

export default function SuggestedQuestions({ onPick, disabled, questions = SUGGESTED_QUESTIONS }: Props) {
  return (
    <ul aria-label="Suggested questions" className="grid gap-2 sm:grid-cols-2">
      {questions.map((question) => (
        <li key={question}>
          <button
            type="button"
            onClick={() => onPick(question)}
            disabled={disabled}
            className="w-full rounded-xl border border-slate-200 px-4 py-3 text-left text-sm hover:border-blue-300 hover:bg-blue-50 disabled:opacity-50 dark:border-slate-700 dark:hover:border-slate-500 dark:hover:bg-slate-900"
          >
            {question}
          </button>
        </li>
      ))}
    </ul>
  );
}
