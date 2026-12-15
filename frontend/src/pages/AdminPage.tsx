import { useEffect, useState, type ReactNode } from "react";

import AnalyticsPanel from "../components/admin/AnalyticsPanel";
import DocumentsPanel from "../components/admin/DocumentsPanel";
import FeedbackList from "../components/admin/FeedbackList";
import { useAuth } from "../context/AuthContext";
import LoginPage from "./LoginPage";
import { ApiError, getAnalytics, listFeedback } from "../services/api";
import type { Analytics, FeedbackItem } from "../types/admin";

type Tab = "analytics" | "documents";

/**
 * The admin dashboard, with the staff login in front of it. The page hides
 * itself from non-admins, but the real protection is on the server: every
 * admin endpoint checks the token and the role.
 */
export default function AdminPage() {
  const { user, checking } = useAuth();
  const [tab, setTab] = useState<Tab>("analytics");

  if (checking) return <Message>Loading…</Message>;
  if (!user) return <LoginPage />;
  if (user.role !== "admin") return <Message>Only administrators can open this page.</Message>;

  return (
    <main className="relative min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto w-full max-w-6xl px-4 py-6">
        <h1 className="mb-4 text-2xl font-semibold">Admin dashboard</h1>
        <div role="tablist" aria-label="Admin sections" className="mb-6 flex gap-1 border-b border-slate-200 dark:border-slate-800">
          {(["analytics", "documents"] as const).map((name) => (
            <button
              key={name}
              type="button"
              role="tab"
              id={`tab-${name}`}
              aria-selected={tab === name}
              aria-controls={`panel-${name}`}
              onClick={() => setTab(name)}
              className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${
                tab === name
                  ? "border-blue-900 text-blue-900 dark:border-blue-400 dark:text-white"
                  : "border-transparent text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
              }`}
            >
              {name === "analytics" ? "Analytics & feedback" : "Documents"}
            </button>
          ))}
        </div>
        <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
          {tab === "analytics" ? <AnalyticsTab /> : <DocumentsPanel />}
        </div>
      </div>
    </main>
  );
}

function AnalyticsTab() {
  const [analytics, setAnalytics] = useState<Analytics | null>(null);
  const [feedback, setFeedback] = useState<FeedbackItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([getAnalytics(), listFeedback()])
      .then(([stats, items]) => {
        setAnalytics(stats);
        setFeedback(items);
      })
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load the analytics."));
  }, []);

  if (error)
    return (
      <p role="alert" className="text-red-700 dark:text-red-400">
        {error}
      </p>
    );
  if (!analytics) return <p className="text-slate-500">Loading…</p>;
  return (
    <div className="space-y-6">
      <AnalyticsPanel analytics={analytics} />
      <FeedbackList items={feedback} />
    </div>
  );
}

function Message({ children }: { children: ReactNode }) {
  return (
    <main className="relative min-h-0 flex-1 overflow-y-auto">
      <p className="mx-auto max-w-3xl px-4 py-10 text-slate-700 dark:text-slate-300">{children}</p>
    </main>
  );
}
