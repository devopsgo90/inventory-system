/**
 * Shared server-side table (T-607): pagination, sorting and the filter
 * params all live in the URL (`page`, `size`, `sort` + caller extras), so
 * views are linkable and survive reloads. Data comes from any list endpoint
 * returning {items, page, page_size, total}.
 */
import { useQuery } from "@tanstack/react-query";
import { Card, Table } from "antd";
import type { ColumnsType } from "antd/es/table/interface";
import type { SorterResult, TablePaginationConfig } from "antd/es/table/interface";
import { useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type { PagedList } from "../api/types";
import { t } from "../lib/locale";

export type FilterValue = string | number | boolean | undefined;

/** Column list type alias kept next to DataTable for feature pages. */
export type DataTableColumns<T> = ColumnsType<T>;

export interface DataTableProps<T extends object> {
  /** List endpoint under /api/v1, e.g. "/items". */
  endpoint: string;
  /** Extra query params (filters). Feature pages keep them in the URL too. */
  params?: Record<string, FilterValue>;
  /** antd columns; set `sorter: true` on server-sortable columns. */
  columns: ColumnsType<T>;
  rowKey: (record: T) => string;
  /** Additive to the query key; include anything not serialised in `params`. */
  extraKey?: unknown[];
  /** Controls above the table (search box, filter selects). */
  toolbar?: React.ReactNode;
  pageSizeOptions?: number[];
}

export const DEFAULT_PAGE_SIZE = 20;

export function DataTable<T extends object>({
  endpoint,
  params = {},
  columns,
  rowKey,
  extraKey = [],
  toolbar,
  pageSizeOptions = [10, 20, 50, 100],
}: DataTableProps<T>) {
  const [searchParams, setSearchParams] = useSearchParams();

  const page = Number(searchParams.get("page") ?? 1) || 1;
  const size = Number(searchParams.get("size") ?? DEFAULT_PAGE_SIZE) || DEFAULT_PAGE_SIZE;
  const sort = searchParams.get("sort");

  const query = useMemo(() => {
    const q: Record<string, FilterValue> = {
      ...params,
      page,
      page_size: size,
      ...(sort ? { sort } : {}),
    };
    // Drop undefined/empty so axios never serialises "undefined".
    return Object.fromEntries(
      Object.entries(q).filter(([, v]) => v !== undefined && v !== ""),
    );
  }, [params, page, size, sort]);

  const { data, isFetching, error } = useQuery({
    queryKey: ["table", endpoint, query, ...extraKey],
    queryFn: ({ signal }) =>
      api.get<PagedList<T>>(endpoint, { params: query, signal }).then((r) => r.data),
  });

  function applyChange(
    pagination: TablePaginationConfig,
    _filters: Record<string, unknown>,
    sorter: SorterResult<T> | SorterResult<T>[],
  ) {
    const single = Array.isArray(sorter) ? sorter[0] : sorter;
    const field = (single?.field ?? single?.columnKey) as string | undefined;
    const nextSort =
      single?.order && field ? (single.order === "ascend" ? field : `-${field}`) : null;

    const newPage = pagination.current ?? 1;
    const newSize = pagination.pageSize ?? size;
    const changedSort = (nextSort ?? "") !== (sort ?? "");
    const changedSize = newSize !== size;

    const next = new URLSearchParams(searchParams);
    if (changedSort || changedSize) next.set("page", "1");
    else if (newPage !== page) next.set("page", String(newPage));

    if (newSize !== DEFAULT_PAGE_SIZE) next.set("size", String(newSize));
    else next.delete("size");
    if (nextSort) next.set("sort", nextSort);
    else next.delete("sort");

    setSearchParams(next, { replace: true });
  }

  return (
    <Card>
      {toolbar}
      <Table<T>
        rowKey={rowKey}
        columns={columns}
        dataSource={data?.items}
        loading={isFetching && !data}
        locale={{ emptyText: error ? t.errors.requestFailed : t.table.empty }}
        showSorterTooltip={false}
        pagination={{
          current: page,
          pageSize: size,
          total: data?.total ?? 0,
          showSizeChanger: true,
          pageSizeOptions,
          showTotal: (total) => `${total} ${t.common.total}`,
        }}
        onChange={applyChange}
        scroll={{ x: "max-content" }}
      />
    </Card>
  );
}
