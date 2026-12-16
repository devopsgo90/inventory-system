/**
 * Hand-written conveniences over the generated OpenAPI types (T-602).
 * Regenerate the base with `npm run gen:api` — never edit schema.d.ts.
 */
import type { components } from "./generated/schema";

export type UserProfile = components["schemas"]["UserProfile"];
export type RoleBrief = components["schemas"]["RoleBrief"];
export type LoginResponse = components["schemas"]["LoginResponse"];
export type TokenResponse = components["schemas"]["TokenResponse"];
export type LowStockCount = components["schemas"]["LowStockCount"];
export type ItemOut = components["schemas"]["ItemOut"];

/** Uniform paged list shape shared by every list endpoint. */
export interface PagedList<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
}

/** Uniform error envelope emitted by the backend (REQUIREMENTS §6.1). */
export interface ErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: { field?: string; message?: string }[];
    request_id?: string;
  };
}
