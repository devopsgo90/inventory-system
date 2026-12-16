/**
 * Current stock (T-710) and low-stock alert (T-711) screens. Both are
 * DataTables over /stock and /stock/low with export (FR-EXP-02/04) and
 * URL-synced filters; the low-stock badge refresh rides on the shared
 * ["stock","low-count"] key (invalidated after postings, see forms).
 */
import { useQuery } from "@tanstack/react-query";
import { Flex, Input, Select, Tag } from "antd";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import type { CategoryOut, LowStockRow, PagedList, StockRow, WarehouseOut } from "../../api/types";
import { DataTable, type DataTableColumns } from "../../components/DataTable";
import { ExportButton } from "../../components/ExportButton";
import { PageHeader } from "../../components/PageHeader";
import { useAuth } from "../auth/authContext";
import { t } from "../../lib/locale";
import { useUrlParam } from "../../lib/urlState";

function useCategoryOptions(enabled: boolean) {
  return useQuery({
    queryKey: ["categories", "options"],
    queryFn: ({ signal }) =>
      api
        .get<PagedList<CategoryOut>>("/categories", {
          params: { page_size: 100, sort: "name" },
          signal,
        })
        .then((r) => r.data.items),
    enabled,
    staleTime: 300_000,
  });
}

function useWarehouseOptions(enabled: boolean) {
  return useQuery({
    queryKey: ["warehouses", "options"],
    queryFn: ({ signal }) =>
      api
        .get<PagedList<WarehouseOut>>("/warehouses", {
          params: { page_size: 100, sort: "name" },
          signal,
        })
        .then((r) => r.data.items),
    enabled,
    staleTime: 300_000,
  });
}

export function CurrentStockPage() {
  const { can } = useAuth();
  const [search, setSearch] = useUrlParam("search");
  const [warehouseId, setWarehouseId] = useUrlParam("warehouse_id");
  const [categoryId, setCategoryId] = useUrlParam("category_id");
  const { data: warehouses } = useWarehouseOptions(can("warehouse:view"));
  const { data: categories } = useCategoryOptions(can("category:view"));

  const columns: DataTableColumns<StockRow> = [
    { title: t.item.sku, dataIndex: "sku", width: 150 },
    {
      title: t.common.item,
      dataIndex: "item_name",
      render: (v: string, row) => <Link to={`/items/${row.item_id}`}>{v}</Link>,
    },
    { title: t.common.warehouse, dataIndex: "warehouse_name", width: 160 },
    { title: t.common.quantity, dataIndex: "quantity", align: "right", width: 120, sorter: true },
    { title: t.common.unit, dataIndex: "unit", width: 90 },
    {
      title: t.item.minStock,
      dataIndex: "min_stock",
      align: "right",
      width: 110,
      responsive: ["lg"],
    },
    {
      title: t.common.status,
      key: "level",
      width: 110,
      render: (_: unknown, row) => {
        if (Number(row.quantity) === 0) return <Tag color="red">{t.stock.outOfStock}</Tag>;
        if (Number(row.min_stock) > 0 && Number(row.quantity) <= Number(row.min_stock)) {
          return <Tag color="orange">{t.stock.lowBadge}</Tag>;
        }
        return <Tag color="green">{t.stock.ok}</Tag>;
      },
    },
  ];

  const params = {
    search: search || undefined,
    warehouse_id: warehouseId || undefined,
    category_id: categoryId || undefined,
  };

  return (
    <>
      <PageHeader
        title={t.stock.currentTitle}
        subtitle={t.stock.currentSubtitle}
        actions={
          can("report:export") ? (
            <ExportButton path="/exports/stock" params={params} filename="stok.xlsx" />
          ) : undefined
        }
      />
      <DataTable<StockRow>
        endpoint="/stock"
        columns={columns}
        rowKey={(r) => `${r.item_id}-${r.warehouse_id}`}
        params={params}
        toolbar={
          <Flex gap={8} style={{ marginBottom: 12 }} wrap>
            <Input.Search
              allowClear
              placeholder={t.common.search}
              defaultValue={search}
              onSearch={(v) => setSearch(v.trim())}
              style={{ width: 260 }}
            />
            <Select
              allowClear
              placeholder={t.stock.filterWarehouse}
              value={warehouseId || undefined}
              onChange={(v) => setWarehouseId(v ?? "")}
              style={{ width: 200 }}
              options={(warehouses ?? []).map((w) => ({ value: String(w.id), label: w.name }))}
            />
            <Select
              allowClear
              placeholder={t.stock.filterCategory}
              value={categoryId || undefined}
              onChange={(v) => setCategoryId(v ?? "")}
              style={{ width: 200 }}
              options={(categories ?? []).map((c) => ({ value: String(c.id), label: c.name }))}
            />
          </Flex>
        }
      />
    </>
  );
}

export function LowStockPage() {
  const { can } = useAuth();
  const [categoryId, setCategoryId] = useUrlParam("category_id");
  const { data: categories } = useCategoryOptions(can("category:view"));

  const columns: DataTableColumns<LowStockRow> = [
    { title: t.item.sku, dataIndex: "sku", width: 150 },
    {
      title: t.common.item,
      dataIndex: "item_name",
      render: (v: string, row) => <Link to={`/items/${row.item_id}`}>{v}</Link>,
    },
    { title: t.common.category, dataIndex: "category_name", width: 160, responsive: ["md"] },
    { title: t.item.minStock, dataIndex: "min_stock", align: "right", width: 110 },
    { title: t.item.totalStock, dataIndex: "total_stock", align: "right", width: 120, sorter: true },
    {
      title: t.stock.shortage,
      dataIndex: "shortage",
      align: "right",
      width: 120,
      render: (v: string, row) => (
        <Tag color={Number(row.total_stock) === 0 ? "red" : "orange"}>{v}</Tag>
      ),
    },
    { title: t.common.unit, dataIndex: "unit", width: 90 },
  ];

  return (
    <>
      <PageHeader
        title={t.stock.lowTitle}
        subtitle={t.stock.lowSubtitle}
        actions={
          can("report:export") ? (
            <ExportButton
              path="/exports/low-stock"
              params={{ category_id: categoryId || undefined }}
              filename="stok-minimum.xlsx"
            />
          ) : undefined
        }
      />
      <DataTable<LowStockRow>
        endpoint="/stock/low"
        columns={columns}
        rowKey={(r) => String(r.item_id)}
        params={{ category_id: categoryId || undefined }}
        toolbar={
          <Flex gap={8} style={{ marginBottom: 12 }} wrap>
            <Select
              allowClear
              placeholder={t.stock.filterCategory}
              value={categoryId || undefined}
              onChange={(v) => setCategoryId(v ?? "")}
              style={{ width: 220 }}
              options={(categories ?? []).map((c) => ({ value: String(c.id), label: c.name }))}
            />
          </Flex>
        }
      />
    </>
  );
}
