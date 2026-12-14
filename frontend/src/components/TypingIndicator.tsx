export default function TypingIndicator() {
  return (
    <div role="status" className="flex items-center gap-1 py-1">
      <span className="sr-only">The assistant is writing an answer</span>
      {[0, 150, 300].map((delay) => (
        <span
          key={delay}
          aria-hidden="true"
          className="h-2 w-2 animate-bounce rounded-full bg-slate-400"
          style={{ animationDelay: `${delay}ms` }}
        />
      ))}
    </div>
  );
}
