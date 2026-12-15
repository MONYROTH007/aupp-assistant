import { getHealthStatus } from "./api";

// The API runs on Render's free plan: it sleeps after about 15 idle minutes,
// takes about a minute to wake up, and then restores its search index
// (status "starting", up to about 90 s more). The chat page calls
// waitUntilAwake() as soon as it opens, so the server wakes while the visitor
// is still typing, and again before a question if the server may have slept.

const CHECK_TIMEOUT_MS = 10_000; // one health check; a sleeping server doesn't answer
const RETRY_DELAY_MS = 3_000;
const SHOW_NOTICE_AFTER_MS = 2_000; // an awake server answers well within this
const GIVE_UP_AFTER_MS = 3 * 60_000; // then let the question go and show its own error

/**
 * Resolves when the API can answer questions. Calls onWaking(true) if that
 * takes a while (the "Waking up" notice), and onWaking(false) at the end.
 * Never rejects: after GIVE_UP_AFTER_MS it resolves anyway.
 */
export async function waitUntilAwake(onWaking: (waking: boolean) => void): Promise<void> {
  const started = Date.now();
  const noticeTimer = setTimeout(() => onWaking(true), SHOW_NOTICE_AFTER_MS);
  try {
    while (Date.now() - started < GIVE_UP_AFTER_MS) {
      const status = await getHealthStatus(CHECK_TIMEOUT_MS);
      // "indexing" (an admin's upload) and "degraded" are not waking up:
      // send the question, and any error shows in the answer.
      if (status !== null && status !== "starting") return;
      onWaking(true);
      await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY_MS));
    }
  } finally {
    clearTimeout(noticeTimer);
    onWaking(false);
  }
}
