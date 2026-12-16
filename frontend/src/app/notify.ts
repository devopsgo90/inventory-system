/**
 * Notification bridge state (T-609). antd v5 wants an App context for
 * message/notification; <NotifyBridge/> (separate file, component-only)
 * captures it here so plain functions — query cache hooks, ExportButton —
 * can raise toasts without prop drilling.
 */
import { toApiError } from "../api/client";
import { t } from "../lib/locale";

type Notifier = (title: string, description?: string) => void;

const consoleFallback: Notifier = (title, description) => {
  console.error(`[notify] ${title}${description ? ` — ${description}` : ""}`);
};

let errorNotifier: Notifier = consoleFallback;

/** Install the antd-backed notifier; returns a restore function. */
export function setErrorNotifier(notifier: Notifier): () => void {
  const previous = errorNotifier;
  errorNotifier = notifier;
  return () => {
    errorNotifier = previous;
  };
}

export function notifyError(err: unknown): void {
  const e = toApiError(err);
  const suffix = e.requestId ? ` [${e.requestId}]` : "";
  const body = e.code === "NETWORK" ? t.errors.network : `${e.message}${suffix}`;
  errorNotifier(
    e.status === 401 || e.code === "UNAUTHENTICATED"
      ? t.errors.sessionExpired
      : t.errors.requestFailed,
    body,
  );
}
