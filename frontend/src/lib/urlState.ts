/**
 * Tiny URL-state helper (Phase 7): feature filters live in the query
 * string so views are linkable and survive reloads, matching DataTable's
 * own page/size/sort convention.
 */
import { useCallback } from "react";
import { useSearchParams } from "react-router-dom";

export function useUrlParam(key: string): [string, (value: string) => void] {
  const [searchParams, setSearchParams] = useSearchParams();
  const value = searchParams.get(key) ?? "";
  const set = useCallback(
    (next: string) => {
      setSearchParams(
        (prev) => {
          const copy = new URLSearchParams(prev);
          if (next === "") copy.delete(key);
          else copy.set(key, next);
          if (next !== prev.get(key)) copy.set("page", "1");
          return copy;
        },
        { replace: true },
      );
    },
    [key, setSearchParams],
  );
  return [value, set];
}

/** Typed variant for numeric params (ids). */
export function useUrlNumber(key: string): [number | undefined, (v: number | undefined) => void] {
  const [raw, set] = useUrlParam(key);
  const num = raw === "" ? undefined : Number(raw);
  return [
    num !== undefined && Number.isFinite(num) ? num : undefined,
    (v) => set(v === undefined ? "" : String(v)),
  ];
}
