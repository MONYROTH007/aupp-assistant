import { absoluteUrl } from "../services/api";
import type { Source } from "../types/chat";

// FAQ answers come from the AUPP Student Portal, which needs an AUPP login: the
// card says so, so a visitor knows why the link may not open for them.
const FAQ_SOURCE_NOTE = "AUPP Student Portal (AUPP login required)";

interface Props {
  answer: string;
  sources: Source[];
}

/**
 * Cards for the sources the answer cites. The server sends every retrieved
 * chunk (sources[0] is [1], and so on); showing only the cited ones keeps the
 * list short and avoids two cards for the same page section. If the answer
 * has no recognisable citation, every source is shown.
 */
export default function SourceCards({ answer, sources }: Props) {
  if (sources.length === 0) return null;

  const cited = citedNumbers(answer).filter((number) => number <= sources.length);
  const numbers = cited.length > 0 ? cited : sources.map((_, index) => index + 1);

  return (
    <section aria-label="Sources" className="mt-3">
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
        Sources
      </h3>
      <ul className="grid gap-2 sm:grid-cols-2">
        {numbers.map((number) => {
          const source = sources[number - 1];
          return (
            <li key={number}>
              <a
                href={sourceLink(source)}
                target="_blank"
                rel="noopener noreferrer"
                className="block h-full rounded-lg border border-slate-200 p-3 text-sm hover:border-blue-300 hover:bg-blue-50 dark:border-slate-700 dark:hover:border-slate-500 dark:hover:bg-slate-900"
              >
                <span className="font-medium">
                  <span className="mr-1 text-blue-800 dark:text-blue-300">[{number}]</span>
                  {source.title}
                </span>
                {source.section_title && (
                  <span className="mt-1 block text-xs text-slate-600 dark:text-slate-400">
                    {lastPart(source.section_title)}
                  </span>
                )}
                {source.document_type === "faq" && (
                  <span className="mt-1 block text-xs text-amber-800 dark:text-amber-300">
                    {FAQ_SOURCE_NOTE}
                  </span>
                )}
                {source.page_number !== null && (
                  <span className="mt-1 block text-xs text-slate-600 dark:text-slate-400">
                    Page {source.page_number}
                  </span>
                )}
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/** The numbers inside citations such as [2] or [1, 3], in order, without repeats. */
function citedNumbers(answer: string): number[] {
  const numbers: number[] = [];
  for (const match of answer.matchAll(/\[(\d+(?:\s*,\s*\d+)*)\]/g)) {
    for (const part of match[1].split(",")) {
      const number = Number(part.trim());
      if (!numbers.includes(number)) numbers.push(number);
    }
  }
  return numbers.sort((a, b) => a - b);
}

/** Section titles are breadcrumbs ("Page > Part > Question"); the last part is the most specific. */
function lastPart(sectionTitle: string): string {
  const parts = sectionTitle.split(" > ");
  return parts[parts.length - 1];
}

/** PDF viewers in browsers open at the page given after #page=.
 * Uploaded PDFs are served by the API, so their URL is a path on it. */
function sourceLink(source: Source): string {
  const url = absoluteUrl(source.url);
  return source.page_number !== null ? `${url}#page=${source.page_number}` : url;
}
