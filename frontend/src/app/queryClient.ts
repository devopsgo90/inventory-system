/**
 * QueryClient factory (T-609): every unhandled query/mutation error also
 * becomes a notification, so feature pages never re-implement it.
 * 401s are swallowed here — the client interceptor already redirects the
 * session to login, and the guard renders the login page.
 */
import { MutationCache, QueryCache, QueryClient } from "@tanstack/react-query";
import { toApiError } from "../api/client";
import { notifyError } from "./notify";

function reportError(err: unknown): void {
  const e = toApiError(err);
  if (e.status === 401 || e.code === "UNAUTHENTICATED") return;
  notifyError(err);
}

export function makeQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: (count, err) => {
          const e = toApiError(err);
          if (e.status === 401 || e.status === 403 || e.status === 404) {
            return false;
          }
          return count < 1;
        },
        staleTime: 15_000,
        refetchOnWindowFocus: false,
      },
    },
    queryCache: new QueryCache({ onError: reportError }),
    mutationCache: new MutationCache({ onError: reportError }),
  });
}
