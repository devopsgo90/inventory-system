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

// Phase 7 module types (T-701..T-716), always from the generated schema.
export type CategoryOut = components["schemas"]["CategoryOut"];
export type WarehouseOut = components["schemas"]["WarehouseOut"];
export type ItemDetail = components["schemas"]["ItemDetail"];
export type WarehouseStock = components["schemas"]["WarehouseStock"];
export type MovementOut = components["schemas"]["MovementOut"];
export type TransactionOut = components["schemas"]["TransactionOut"];
export type LineOut = components["schemas"]["LineOut"];
export type TransactionPost = components["schemas"]["TransactionPost"];
export type LineIn = components["schemas"]["LineIn"];
export type StockRow = components["schemas"]["StockRow"];
export type LowStockRow = components["schemas"]["LowStockRow"];
export type AvailabilityOut = components["schemas"]["AvailabilityOut"];
export type StockCardOut = components["schemas"]["StockCardOut"];
export type StockCardRow = components["schemas"]["StockCardRow"];
export type DashboardSummary = components["schemas"]["DashboardSummary"];
export type MovementsOut = components["schemas"]["MovementsOut"];
export type MovementDay = components["schemas"]["MovementDay"];
export type RecentTransactionsOut = components["schemas"]["RecentTransactionsOut"];
export type RecentTransaction = components["schemas"]["RecentTransaction"];
export type StockDistributionOut = components["schemas"]["StockDistributionOut"];
export type DistributionRow = components["schemas"]["DistributionRow"];
export type AuditLogRow = components["schemas"]["AuditLogRow"];
export type UserOut = components["schemas"]["UserOut"];
export type RoleOut = components["schemas"]["RoleOut"];
export type PermissionOut = components["schemas"]["PermissionOut"];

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
