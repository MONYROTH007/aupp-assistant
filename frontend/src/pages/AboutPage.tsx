import { Link } from "react-router";

export default function AboutPage() {
  return (
    <main className="relative min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto w-full max-w-3xl space-y-5 px-4 py-8 leading-relaxed">
        <h1 className="text-2xl font-semibold">About AUPP Assistant</h1>

        <p>
          AUPP Assistant answers questions about the American University of Phnom Penh: admissions, programs,
          tuition, scholarships, international admissions, the academic calendar, student policies and general
          university information.
        </p>

        <section className="space-y-2">
          <h2 className="text-lg font-semibold">Where the answers come from</h2>
          <p>
            Answers are written only from official AUPP web pages and documents, and each answer lists the sources
            it used. If the information isn't there, the assistant says so instead of guessing.
          </p>
        </section>

        <section className="space-y-2">
          <h2 className="text-lg font-semibold">Answers can be wrong</h2>
          <p>
            The assistant can misread a source, and AUPP pages can change. Always check important details, such as
            fees, deadlines and requirements, with the official AUPP website or the relevant AUPP office before you
            rely on them.
          </p>
        </section>

        <section className="space-y-2">
          <h2 className="text-lg font-semibold">Your privacy</h2>
          <p>
            Your questions are processed by a third-party AI service (Google Gemini). Please don't enter personal
            information, such as your name, ID numbers, contact details or grades.
          </p>
        </section>

        <p>
          <Link to="/" className="text-blue-700 underline dark:text-blue-300">
            Ask a question
          </Link>
        </p>

        <p className="border-t border-slate-200 pt-4 text-sm text-slate-500 dark:border-slate-800 dark:text-slate-400">
          AUPP staff:{" "}
          <Link to="/admin" className="underline">
            staff login
          </Link>
        </p>
      </div>
    </main>
  );
}
