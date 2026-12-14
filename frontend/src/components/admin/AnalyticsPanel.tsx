import { useState } from "react";

import type { Analytics } from "../../types/admin";

const percent = (value: number) => `${Math.round(value * 100)}%`;
const number = (value: number) => value.toLocaleString("en-US");

/** Headline numbers, questions per day, and the most asked questions. */
export default function AnalyticsPanel({ analytics }: { analytics: Analytics }) {
  const ratings = analytics.helpful + analytics.not_helpful;
  return (
    <div className="space-y-6">
      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile label="Questions asked" value={number(analytics.total_questions)} />
        <StatTile
          label="Refusal rate"
          value={percent(analytics.refusal_rate)}
          detail={`${number(analytics.refusals)} of ${number(analytics.total_answers)} answers`}
        />
        <StatTile
          label="Rated helpful"
          value={analytics.helpful_ratio === null ? "–" : percent(analytics.helpful_ratio)}
          detail={ratings ? `${number(analytics.helpful)} of ${number(ratings)} ratings` : "No ratings yet"}
        />
        <StatTile label="Rated not helpful" value={number(analytics.not_helpful)} detail="answers" />
      </dl>

      <QuestionsPerDayChart days={analytics.questions_per_day} />

      <section aria-labelledby="top-questions" className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
        <h3 id="top-questions" className="mb-3 font-semibold">
          Top questions
        </h3>
        {analytics.top_questions.length === 0 ? (
          <p className="text-sm text-slate-500 dark:text-slate-400">No questions yet.</p>
        ) : (
          <table className="w-full text-sm">
            <thead className="sr-only">
              <tr>
                <th>Question</th>
                <th>Times asked</th>
              </tr>
            </thead>
            <tbody>
              {analytics.top_questions.map((item) => (
                <tr key={item.question} className="border-t border-slate-100 first:border-t-0 dark:border-slate-800">
                  <td className="py-1.5 pr-3">{item.question}</td>
                  <td className="py-1.5 text-right tabular-nums text-slate-600 dark:text-slate-400">{item.count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}

function StatTile({ label, value, detail }: { label: string; value: string; detail?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
      <dt className="text-sm text-slate-600 dark:text-slate-400">{label}</dt>
      <dd className="mt-1 text-2xl font-semibold">{value}</dd>
      {detail && <dd className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">{detail}</dd>}
    </div>
  );
}

const CHART_HEIGHT = 160; // px, plot area only

/**
 * One column per day, one hue (blue #257de0, #338ced in dark mode; both pass
 * the dataviz palette checks). Columns are at most 24px wide with a 2px gap,
 * rounded only at the top. Hover or focus a column for its date and count; the
 * busiest day is labelled; every value is also in the table view.
 */
function QuestionsPerDayChart({ days }: { days: { day: string; questions: number }[] }) {
  const [active, setActive] = useState<number | null>(null);
  const max = Math.max(...days.map((d) => d.questions), 0);
  const top = niceCeiling(max);
  const ticks = [0, top / 2, top];
  const busiest = max > 0 ? days.findIndex((d) => d.questions === max) : -1;

  return (
    <section aria-labelledby="per-day" className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
      <h3 id="per-day" className="font-semibold">
        Questions per day
      </h3>
      <p className="mb-6 text-xs text-slate-500 dark:text-slate-400">
        Last {days.length} days, Cambodian time. Includes test questions.
      </p>

      <div className="flex gap-2">
        {/* Y axis */}
        <div className="relative w-8 shrink-0 text-right text-xs tabular-nums text-slate-500 dark:text-slate-400" style={{ height: CHART_HEIGHT }} aria-hidden="true">
          {ticks.map((tick) => (
            <span key={tick} className="absolute right-0 -translate-y-1/2" style={{ bottom: `${(tick / top) * 100}%` }}>
              {tick}
            </span>
          ))}
        </div>

        <div className="relative min-w-0 flex-1">
          {/* Gridlines: hairline, solid, recessive */}
          <div className="pointer-events-none absolute inset-x-0 top-0" style={{ height: CHART_HEIGHT }} aria-hidden="true">
            {ticks.map((tick) => (
              <div
                key={tick}
                className={`absolute inset-x-0 h-px ${tick === 0 ? "bg-[#c2c2c2] dark:bg-[#474747]" : "bg-[#e7e7e7] dark:bg-[#303030]"}`}
                style={{ bottom: `${(tick / top) * 100}%` }}
              />
            ))}
          </div>

          {/* Columns */}
          <ul className="relative flex items-end gap-[2px]" style={{ height: CHART_HEIGHT }} aria-label="Questions per day">
            {days.map((d, index) => (
              <li key={d.day} className="flex h-full min-w-0 flex-1 justify-center">
                <button
                  type="button"
                  className="group relative flex h-full w-full max-w-6 items-end justify-center focus:outline-none"
                  onMouseEnter={() => setActive(index)}
                  onMouseLeave={() => setActive(null)}
                  onFocus={() => setActive(index)}
                  onBlur={() => setActive(null)}
                  aria-label={`${formatDay(d.day)}: ${d.questions} question${d.questions === 1 ? "" : "s"}`}
                >
                  {index === busiest && (
                    <span
                      className="absolute whitespace-nowrap pb-0.5 text-xs font-medium text-slate-700 dark:text-slate-200"
                      style={{ bottom: `${(d.questions / top) * 100}%` }}
                      aria-hidden="true"
                    >
                      {d.questions}
                    </span>
                  )}
                  {d.questions > 0 && (
                    <span
                      className={`w-full rounded-t-[4px] bg-[#257de0] group-focus-visible:ring-2 group-focus-visible:ring-slate-900 dark:bg-[#338ced] dark:group-focus-visible:ring-white ${
                        active === index ? "opacity-80" : ""
                      }`}
                      style={{ height: `${(d.questions / top) * 100}%` }}
                    />
                  )}
                </button>
              </li>
            ))}
          </ul>

          {/* Tooltip: the value leads, the date follows */}
          {active !== null && (
            <div
              role="status"
              className="pointer-events-none absolute -top-2 z-10 -translate-x-1/2 -translate-y-full rounded-md border border-slate-200 bg-white px-2 py-1 text-xs shadow-sm dark:border-slate-700 dark:bg-slate-900"
              style={{ left: `${((active + 0.5) / days.length) * 100}%` }}
            >
              <span className="font-semibold">{days[active].questions}</span>{" "}
              <span className="text-slate-500 dark:text-slate-400">{formatDay(days[active].day)}</span>
            </div>
          )}

          {/* X axis: first, middle and last day */}
          <div className="mt-1 flex justify-between text-xs text-slate-500 dark:text-slate-400" aria-hidden="true">
            <span>{formatDay(days[0]?.day)}</span>
            <span>{formatDay(days[Math.floor(days.length / 2)]?.day)}</span>
            <span>{formatDay(days[days.length - 1]?.day)}</span>
          </div>
        </div>
      </div>

      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-slate-600 dark:text-slate-400">Show as table</summary>
        <table className="mt-2 w-full max-w-xs">
          <thead>
            <tr className="text-left text-xs text-slate-500 dark:text-slate-400">
              <th className="py-1 font-medium">Day</th>
              <th className="py-1 text-right font-medium">Questions</th>
            </tr>
          </thead>
          <tbody>
            {[...days].reverse().map((d) => (
              <tr key={d.day} className="border-t border-slate-100 dark:border-slate-800">
                <td className="py-1">{formatDay(d.day)}</td>
                <td className="py-1 text-right tabular-nums">{d.questions}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  );
}

/** A round axis maximum: 4 -> 4, 7 -> 8, 13 -> 20, 72 -> 80. Always even, so the middle tick is whole. */
function niceCeiling(value: number): number {
  if (value <= 4) return 4;
  const magnitude = 10 ** Math.floor(Math.log10(value));
  for (const step of [1, 2, 4, 5, 8, 10]) {
    if (step * magnitude >= value && (step * magnitude) % 2 === 0) return step * magnitude;
  }
  return 10 * magnitude;
}

function formatDay(day: string | undefined): string {
  if (!day) return "";
  // "2026-12-11" is a calendar day; parse it as such, not as UTC midnight.
  const [year, month, date] = day.split("-").map(Number);
  return new Date(year, month - 1, date).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}
