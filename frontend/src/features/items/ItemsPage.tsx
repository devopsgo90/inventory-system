/**
 * Items list (T-703): search (SKU/name/barcode), category / active /
 * low-stock filters in the URL, Excel export honouring the filters
 * (FR-ITEM-02, FR-EXP-01).
 */
import { PlusOutlined } from "@ant-design/icons";
import { useQuery } from "@tanstack/react-query";
import { Button, Checkbox, Flex, Input, Select, Space, Tag } from "antd";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import type { CategoryOut, ItemOut, PagedList } from "../../api/types";
import { DataTable, type DataTableColumns } from "../../components/DataTable";
import { ExportButton } from "../../components/ExportButton";
import { PageHeader } from "../../components/PageHeader";
import { useAuth } from "../auth/authContext";
import { t } from "../../lib/locale";
import { ItemPhotoThumb } from "./ItemPhoto";
import { useUrlParam } from "../../lib/urlState";

export default function ItemsPage() {
  const { can } = useAuth();
  const manage = can("item:manage");
  const [search, setSearch] = useUrlParam("search");
  const [categoryId, setCategoryId] = useUrlParam("category_id");
  const [active, setActive] = useUrlParam("active");
  const [low, setLow] = useUrlParam("low_stock");

  const { data: categories } = useQuery({
    queryKey: ["categories", "options"],
    queryFn: ({ signal }) =>
      api
        .get<PagedList<CategoryOut>>("/categories", {
          params: { page_size: 100, active: true, sort: "name" },
          signal,
        })
        .then((r) => r.data.items),
    enabled: can("category:view"),
    staleTime: 300_000,
  });

  const columns: DataTableColumns<ItemOut> = [
    {
      title: t.item.sku,
      dataIndex: "sku",
      sorter: true,
      width: 150,
      render: (v: string, row) => <Link to={`/items/${row.id}`}>{v}</Link>,
    },
    {
      title: t.common.name,
      dataIndex: "name",
      sorter: true,
      render: (name: string, row) => (
        <Space>
          <ItemPhotoThumb itemId={row.id} hasPhoto={!!row.has_photo} size={32} />
          <span>{name}</span>
        </Space>
      ),
    },
    { title: t.common.category, dataIndex: ["category", "name"], responsive: ["md"] },
    { title: t.common.unit, dataIndex: "unit", width: 90, responsive: ["lg"] },
    {
      title: t.item.minStock,
      dataIndex: "min_stock",
      align: "right",
      width: 110,
      responsive: ["lg"],
    },
    {
      title: t.item.totalStock,
      dataIndex: "total_stock",
      align: "right",
      width: 110,
      render: (v: string | null) => v ?? "0",
    },
    {
      title: t.common.status,
      dataIndex: "is_active",
      width: 110,
      render: (v: boolean) => (
        <Tag color={v ? "green" : "default"}>{v ? t.common.active : t.common.inactive}</Tag>
      ),
    },
    ...(manage
      ? [
          {
            title: t.common.actions,
            key: "actions",
            width: 110,
            render: (_: unknown, row: ItemOut) => (
              <Link to={`/items/${row.id}/edit`}>{t.common.edit}</Link>
            ),
          },
        ]
      : []),
  ];

  const exportParams = {
    search: search || undefined,
    category_id: categoryId || undefined,
    active: active || undefined,
    low_stock: low || undefined,
  };

  return (
    <>
      <PageHeader
        title={t.item.listTitle}
        actions={
          <Space>
            {can("report:export") && (
              <ExportButton
                path="/exports/items"
                params={exportParams}
                filename="barang.xlsx"
              />
            )}
            {manage && (
              <Button type="primary" icon={<PlusOutlined />}>
                <Link to="/items/new">{t.item.new}</Link>
              </Button>
            )}
          </Space>
        }
      />
      <DataTable<ItemOut>
        endpoint="/items"
        columns={columns}
        rowKey={(r) => String(r.id)}
        params={{
          search: search || undefined,
          category_id: categoryId || undefined,
          active: active || undefined,
          low_stock: low === "true" ? true : undefined,
        }}
        toolbar={
          <Flex gap={8} style={{ marginBottom: 12 }} wrap>
            <Input.Search
              allowClear
              placeholder={t.itemSelect.placeholder}
              defaultValue={search}
              onSearch={(v) => setSearch(v.trim())}
              style={{ width: 300 }}
            />
            <Select
              allowClear
              placeholder={t.common.category}
              value={categoryId || undefined}
              onChange={(v) => setCategoryId(v ?? "")}
              style={{ width: 200 }}
              options={(categories ?? []).map((c) => ({ value: String(c.id), label: c.name }))}
            />
            <Select
              allowClear
              placeholder={t.common.status}
              value={active || undefined}
              onChange={(v) => setActive(v ?? "")}
              style={{ width: 140 }}
              options={[
                { value: "true", label: t.common.active },
                { value: "false", label: t.common.inactive },
              ]}
            />
            <Checkbox
              checked={low === "true"}
              onChange={(e) => setLow(e.target.checked ? "true" : "")}
            >
              {t.item.filterLow}
            </Checkbox>
          </Flex>
        }
      />
    </>
  );
}
