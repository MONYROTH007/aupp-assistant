import ReactMarkdown from "react-markdown";

import type { Message } from "../types/chat";
import FeedbackButtons from "./FeedbackButtons";
import SourceCards from "./SourceCards";
import SuggestedQuestions from "./SuggestedQuestions";
import TypingIndicator from "./TypingIndicator";
import UserMessageBubble from "./UserMessageBubble";

interface Props {
  message: Message;
  onRetry: (assistantId: string) => void;
  retryDisabled: boolean;
  /** For questions: whether this one can be edited (the latest, while no answer is arriving). */
  canEdit: boolean;
  onEdit: (messageId: string, question: string) => void;
  /** Asks a suggested question (shown after small talk). */
  onAsk: (question: string) => void;
}

export default function MessageBubble({ message, onRetry, retryDisabled, canEdit, onEdit, onAsk }: Props) {
  if (message.role === "user") {
    return <UserMessageBubble message={message} canEdit={canEdit} onEdit={onEdit} />;
  }

  const waitingForFirstToken = message.status === "streaming" && message.content === "";

  return (
    <div className="flex justify-start">
      <div className="w-full max-w-[95%] rounded-2xl rounded-bl-sm bg-slate-100 px-4 py-3 dark:bg-slate-900">
        <span className="sr-only">AUPP Assistant: </span>
        {waitingForFirstToken ? (
          <TypingIndicator />
        ) : (
          // Raw HTML in the answer is not rendered (react-markdown's default), only Markdown.
          <div className="markdown leading-relaxed">
            <ReactMarkdown
              components={{
                a: ({ href, children }) => (
                  <a href={href} target="_blank" rel="noopener noreferrer">
                    {children}
                  </a>
                ),
              }}
            >
              {message.content}
            </ReactMarkdown>
          </div>
        )}

        {message.status === "error" && (
          <div role="alert" className="mt-2 flex flex-wrap items-center gap-3">
            <p className="text-sm text-red-700 dark:text-red-400">{message.error}</p>
            <button
              type="button"
              onClick={() => onRetry(message.id)}
              disabled={retryDisabled}
              className="rounded-md border border-red-300 px-3 py-1 text-sm font-medium text-red-800 hover:bg-red-50 disabled:opacity-50 dark:border-red-800 dark:text-red-300 dark:hover:bg-red-950"
            >
              Try again
            </button>
          </div>
        )}

        {message.status === "done" && (
          <>
            <SourceCards answer={message.content} sources={message.sources} />
            {/* After small talk, a refusal or a general answer: questions to try, so it's never a dead end. */}
            {message.suggestions?.length ? (
              <div className="mt-3">
                <SuggestedQuestions questions={message.suggestions} onPick={onAsk} disabled={retryDisabled} />
              </div>
            ) : null}
            {/* Fixed replies (small talk, questions about the assistant) have nothing to rate;
                refusals and general answers keep feedback, so staff see what visitors
                couldn't find or what was wrong. */}
            {message.messageId && (!message.intent || message.intent === "general") && (
              <FeedbackButtons messageId={message.messageId} />
            )}
          </>
        )}
      </div>
    </div>
  );
}

