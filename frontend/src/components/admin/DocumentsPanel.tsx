import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import * as api from "../../services/api";
import type { AdminDocument, DocumentChunk, IngestionLog } from "../../types/admin";

const POLL_MS = 3000;

const STATUS_STYLE: Record<AdminDocument["status"], string> = {
  indexed: "bg-green-50 text-green-800 dark:bg-green-950 dark:text-green-300",
  pending: "bg-amber-50 text-amber-800 dark:bg-amber-950 dark:text-amber-300",
  failed: "bg-red-50 text-red-800 dark:bg-red-950 dark:text-red-300",
};
const STATUS_ICON: Record<AdminDocument["status"], string> = { indexed: "✓", pending: "…", failed: "✕" };

/**
 * The knowledge base: every document with its status, version, last indexed
 * time and chunk count; upload a PDF, re-index one or all seed sources, see a
 * document's chunks, delete it, and read the ingestion log. While anything is
 * being indexed the list is reloaded every few seconds.
 */
export default function DocumentsPanel() {
  const [documents, setDocuments] = useState<AdminDocument[]>([]);
  const [logs, setLogs] = useState<IngestionLog[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [notice, setNotice] = useState<{ text: string; error: boolean } | null>(null);
  const [filter, setFilter] = useState("");
  const [chunksFor, setChunksFor] = useState<AdminDocument | null>(null);

  const reload = useCallback(async () => {
    try {
      const [docs, latestLogs] = await Promise.all([api.listDocuments(), api.listIngestionLogs()]);
      setDocuments(docs);
      setLogs(latestLogs);
    } catch (error) {
      setNotice({ text: messageOf(error), error: true });
    } finally {
      setLoaded(true);
    }
  }, []);

  useEffect(() => {
    reload();
  }, [reload]);

  const anyPending = documents.some((d) => d.status === "pending");
  useEffect(() => {
    if (!anyPending) return;
    const timer = setInterval(reload, POLL_MS);
    return () => clearInterval(timer);
  }, [anyPending, reload]);

  /** Run an action, show its message (or error), then reload the list. */
  async function run(action: () => Promise<{ message: string } | void>, doneText?: string) {
    setNotice(null);
    try {
      const result = await action();
      setNotice({ text: (result && result.message) || doneText || "Done.", error: false });
    } catch (error) {
      setNotice({ text: messageOf(error), error: true });
    }
    await reload();
  }

  function remove(doc: AdminDocument) {
    const what = doc.is_upload ? "this uploaded PDF" : "this document (it will come back if all seed sources are refreshed)";
    if (!window.confirm(`Delete "${doc.title}"?\n\nThis removes ${what} and all its chunks from the search index.`)) return;
    run(() => api.deleteDocument(doc.id), `Deleted "${doc.title}".`);
  }

  function refreshAll() {
    if (!window.confirm("Re-index every seed source? Unchanged pages are skipped, but this can take several minutes.")) return;
    run(() => api.refreshDocuments());
  }

  const shown = documents.filter((d) => d.title.toLowerCase().includes(filter.trim().toLowerCase()));
  const totalChunks = documents.reduce((sum, d) => sum + d.chunk_count, 0);

  return (
    <div className="space-y-6">
      <UploadForm onUpload={(file, title) => run(() => api.uploadPdf(file, title))} busy={anyPending} />

      {notice && (
        <p
          role={notice.error ? "alert" : "status"}
          className={`rounded-md px-3 py-2 text-sm ${
            notice.error
              ? "bg-red-50 text-red-800 dark:bg-red-950 dark:text-red-300"
              : "bg-blue-50 text-blue-900 dark:bg-slate-800 dark:text-slate-100"
          }`}
        >
          {notice.text}
        </p>
      )}

      <section aria-labelledby="documents-heading" className="rounded-xl border border-slate-200 dark:border-slate-800">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 p-4 dark:border-slate-800">
          <div className="mr-auto">
            <h3 id="documents-heading" className="font-semibold">
              Documents
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {documents.length} documents, {totalChunks.toLocaleString("en-US")} chunks
              {anyPending && " · indexing…"}
            </p>
          </div>
          <input
            type="search"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Filter by title"
            aria-label="Filter documents by title"
            className="w-48 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-900"
          />
          <button
            type="button"
            onClick={refreshAll}
            disabled={anyPending}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:hover:bg-slate-800"
          >
            Refresh all seed sources
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-sm">
            <thead>
              <tr className="text-left text-xs text-slate-500 dark:text-slate-400">
                <th className="px-4 py-2 font-medium">Title</th>
                <th className="px-2 py-2 font-medium">Status</th>
                <th className="px-2 py-2 text-right font-medium">Version</th>
                <th className="px-2 py-2 text-right font-medium">Chunks</th>
                <th className="px-2 py-2 font-medium">Last indexed</th>
                <th className="px-4 py-2 text-right font-medium">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {!loaded && (
                <tr>
                  <td colSpan={6} className="px-4 py-3 text-slate-500">
                    Loading…
                  </td>
                </tr>
              )}
              {shown.map((doc) => (
                <tr key={doc.id} className="border-t border-slate-100 align-top dark:border-slate-800">
                  <td className="max-w-xs px-4 py-2">
                    <a
                      href={api.absoluteUrl(doc.source_url)}
                      target="_blank"
                      rel="noreferrer"
                      className="font-medium hover:underline"
                    >
                      {doc.title}
                    </a>
                    <div className="text-xs text-slate-500 dark:text-slate-400">
                      {doc.document_type === "pdf" ? "PDF" : "Web page"}
                      {doc.is_upload && " · uploaded"}
                    </div>
                    {doc.status === "failed" && doc.last_message && (
                      <div className="mt-1 text-xs text-red-700 dark:text-red-400">{doc.last_message}</div>
                    )}
                  </td>
                  <td className="px-2 py-2">
                    <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_STYLE[doc.status]}`}>
                      <span aria-hidden="true">{STATUS_ICON[doc.status]} </span>
                      {doc.status}
                    </span>
                  </td>
                  <td className="px-2 py-2 text-right tabular-nums">{doc.version}</td>
                  <td className="px-2 py-2 text-right tabular-nums">{doc.chunk_count}</td>
                  <td className="whitespace-nowrap px-2 py-2 text-slate-600 dark:text-slate-400">
                    {formatTime(doc.last_indexed_at)}
                  </td>
                  <td className="whitespace-nowrap px-4 py-2 text-right">
                    <RowButton onClick={() => setChunksFor(doc)} disabled={doc.chunk_count === 0}>
                      Chunks
                    </RowButton>
                    <RowButton
                      onClick={() => run(() => api.refreshDocuments([doc.id]))}
                      disabled={anyPending}
                    >
                      Re-index
                    </RowButton>
                    <RowButton onClick={() => remove(doc)} disabled={anyPending} danger>
                      Delete
                    </RowButton>
                  </td>
                </tr>
              ))}
              {loaded && shown.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-3 text-slate-500 dark:text-slate-400">
                    No documents match.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <IngestionLogList logs={logs} />

      {chunksFor && <ChunksDialog document={chunksFor} onClose={() => setChunksFor(null)} />}
    </div>
  );
}

function UploadForm({ onUpload, busy }: { onUpload: (file: File, title: string) => Promise<void>; busy: boolean }) {
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [sending, setSending] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    setSending(true);
    await onUpload(file, title);
    setSending(false);
    setFile(null);
    setTitle("");
    if (fileInput.current) fileInput.current.value = "";
  }

  return (
    <form
      onSubmit={submit}
      aria-labelledby="upload-heading"
      className="rounded-xl border border-slate-200 p-4 dark:border-slate-800"
    >
      <h3 id="upload-heading" className="font-semibold">
        Upload a PDF
      </h3>
      <p className="mb-3 text-xs text-slate-500 dark:text-slate-400">
        Official AUPP documents only. Uploading a file with the same name as an earlier upload replaces it.
      </p>
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <label htmlFor="upload-file" className="mb-1 block text-sm font-medium">
            File
          </label>
          <input
            id="upload-file"
            ref={fileInput}
            type="file"
            accept="application/pdf,.pdf"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="block text-sm file:mr-3 file:rounded-md file:border-0 file:bg-slate-100 file:px-3 file:py-1.5 file:text-sm dark:file:bg-slate-800 dark:file:text-slate-100"
          />
        </div>
        <div className="min-w-48 flex-1">
          <label htmlFor="upload-title" className="mb-1 block text-sm font-medium">
            Title <span className="font-normal text-slate-500">(optional)</span>
          </label>
          <input
            id="upload-title"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Defaults to the file name"
            className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-900"
          />
        </div>
        <button
          type="submit"
          disabled={!file || sending || busy}
          className="rounded-lg bg-blue-900 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-800 disabled:opacity-50 dark:bg-blue-600 dark:hover:bg-blue-500"
        >
          {sending ? "Uploading…" : "Upload and index"}
        </button>
      </div>
    </form>
  );
}

function IngestionLogList({ logs }: { logs: IngestionLog[] }) {
  return (
    <section aria-labelledby="log-heading" className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
      <h3 id="log-heading" className="font-semibold">
        Ingestion log
      </h3>
      <p className="mb-3 text-xs text-slate-500 dark:text-slate-400">The latest {logs.length} runs, newest first.</p>
      {logs.length === 0 ? (
        <p className="text-sm text-slate-500 dark:text-slate-400">No runs yet.</p>
      ) : (
        <ul className="relative max-h-80 space-y-2 overflow-y-auto text-sm">
          {logs.map((log) => (
            <li key={log.id} className="border-t border-slate-100 pt-2 first:border-t-0 first:pt-0 dark:border-slate-800">
              <div className="flex flex-wrap gap-x-2">
                <span className="font-medium">{log.document_title}</span>
                <span
                  className={
                    log.status === "failed"
                      ? "text-red-700 dark:text-red-400"
                      : log.status === "running"
                        ? "text-amber-700 dark:text-amber-400"
                        : "text-green-700 dark:text-green-400"
                  }
                >
                  {log.status === "failed" ? "✕ failed" : log.status === "running" ? "… running" : "✓ success"}
                </span>
                <span className="text-slate-500 dark:text-slate-400">{formatTime(log.started_at)}</span>
              </div>
              {log.message && <div className="text-slate-600 dark:text-slate-400">{log.message}</div>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function ChunksDialog({ document, onClose }: { document: AdminDocument; onClose: () => void }) {
  const [chunks, setChunks] = useState<DocumentChunk[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    dialog.current?.showModal();
    api
      .getDocumentChunks(document.id)
      .then(setChunks)
      .catch((e) => setError(messageOf(e)));
  }, [document.id]);

  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      aria-labelledby="chunks-heading"
      className="m-auto w-[min(48rem,calc(100%-2rem))] rounded-xl bg-white p-0 text-slate-900 backdrop:bg-black/40 dark:bg-slate-900 dark:text-slate-100"
    >
      <div className="flex items-center gap-3 border-b border-slate-200 p-4 dark:border-slate-800">
        <h3 id="chunks-heading" className="mr-auto font-semibold">
          {document.title} — {document.chunk_count} chunks
        </h3>
        <button
          type="button"
          onClick={() => dialog.current?.close()}
          className="rounded-md px-2 py-1 text-sm hover:bg-slate-100 dark:hover:bg-slate-800"
        >
          Close
        </button>
      </div>
      <div className="relative max-h-[70vh] space-y-3 overflow-y-auto p-4 text-sm">
        {error && <p role="alert" className="text-red-700 dark:text-red-400">{error}</p>}
        {!chunks && !error && <p className="text-slate-500">Loading…</p>}
        {chunks?.map((chunk) => (
          <article key={chunk.chunk_index} className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
            <p className="mb-1 text-xs text-slate-500 dark:text-slate-400">
              #{chunk.chunk_index + 1}
              {chunk.section_title && ` · ${chunk.section_title}`}
              {chunk.page_number !== null && ` · page ${chunk.page_number}`}
            </p>
            <p className="whitespace-pre-wrap">{chunk.content}</p>
          </article>
        ))}
      </div>
    </dialog>
  );
}

function RowButton(props: { onClick: () => void; disabled?: boolean; danger?: boolean; children: string }) {
  return (
    <button
      type="button"
      onClick={props.onClick}
      disabled={props.disabled}
      className={`ml-1 rounded-md px-2 py-1 text-xs font-medium disabled:opacity-40 ${
        props.danger
          ? "text-red-700 hover:bg-red-50 dark:text-red-400 dark:hover:bg-red-950"
          : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
      }`}
    >
      {props.children}
    </button>
  );
}

function messageOf(error: unknown): string {
  return error instanceof api.ApiError ? error.message : "Something went wrong. Please try again.";
}

export function formatTime(value: string | null): string {
  if (!value) return "–";
  return new Date(value).toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
