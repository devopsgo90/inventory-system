/**
 * Item detail (T-705): stock per warehouse, recent movements and the
 * stock-card tab (FR-HIST-03) with its own date/warehouse filters and
 * export (FR-EXP-05). Manage actions live here too (FR-ITEM-04/05).
 */
import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  Alert,
  App,
  Button,
  Card,
  DatePicker,
  Descriptions,
  Flex,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
} from "antd";
import type { ColumnsType } from "antd/es/table/interface";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, ApiError } from "../../api/client";
import type {
  ItemDetail as ItemDetailT,
  ItemOut,
  MovementOut,
  PagedList,
  StockCardOut,
  StockCardRow,
  WarehouseOut,
  WarehouseStock,
} from "../../api/types";
import { confirmDialog } from "../../components/ConfirmDialog";
import { ExportButton } from "../../components/ExportButton";
import { PageHeader } from "../../components/PageHeader";
import { useAuth } from "../auth/authContext";
import { ItemPhotoThumb } from "./ItemPhoto";
import { t } from "../../lib/locale";

function movementsColumns(): ColumnsType<MovementOut> {
  return [
    {
      title: t.trx.detailTitle,
      dataIndex: "transaction_no",
      render: (v: string, row) => <Link to={`/transactions/${row.transaction_id}`}>{v}</Link>,
    },
    {
      title: t.trx.filterType,
      dataIndex: "type",
      width: 90,
      render: (v: string) => (
        <Tag color={v === "IN" ? "green" : "orange"}>
          {v === "IN" ? t.trx.typeIn : t.trx.typeOut}
        </Tag>
      ),
    },
    {
      title: t.common.status,
      dataIndex: "status",
      width: 110,
      render: (v: string) =>
        v === "voided" ? <Tag color="red">{t.trx.statusVoided}</Tag> : t.trx.statusPosted,
    },
    { title: t.trx.docDate, dataIndex: "transaction_date", width: 120 },
    { title: t.common.quantity, dataIndex: "quantity", align: "right", width: 100 },
    { title: t.trx.balanceAfter, dataIndex: "balance_after", align: "right", width: 110 },
    { title: t.common.warehouse, dataIndex: "warehouse_name", width: 140 },
  ];
}

function StockCardTab({ itemId }: { itemId: number }) {
  const { can } = useAuth();
  const [warehouseId, setWarehouseId] = useState<number | undefined>();
  const [range, setRange] = useState<[string, string] | null>(null);

  const { data: warehouses } = useQuery({
    queryKey: ["warehouses", "options"],
    queryFn: ({ signal }) =>
      api
        .get<PagedList<WarehouseOut>>("/warehouses", {
          params: { page_size: 100, sort: "name" },
          signal,
        })
        .then((r) => r.data.items),
    enabled: can("warehouse:view"),
    staleTime: 300_000,
  });

  const params = {
    ...(warehouseId ? { warehouse_id: warehouseId } : {}),
    ...(range?.[0] ? { date_from: range[0] } : {}),
    ...(range?.[1] ? { date_to: range[1] } : {}),
  };

  const { data, isFetching } = useQuery({
    queryKey: ["stock-card", itemId, params],
    queryFn: ({ signal }) =>
      api
        .get<StockCardOut>(`/items/${itemId}/stock-card`, { params, signal })
        .then((r) => r.data),
  });

  const columns: ColumnsType<StockCardRow> = [
    {
      title: t.trx.detailTitle,
      dataIndex: "transaction_no",
      render: (v: string, row) => <Link to={`/transactions/${row.transaction_id}`}>{v}</Link>,
    },
    {
      title: t.trx.filterType,
      dataIndex: "type",
      width: 90,
      render: (v: string) => (
        <Tag color={v === "IN" ? "green" : "orange"}>
          {v === "IN" ? t.trx.typeIn : t.trx.typeOut}
        </Tag>
      ),
    },
    { title: t.trx.docDate, dataIndex: "effective_date", width: 120 },
    { title: t.common.quantity, dataIndex: "quantity", align: "right", width: 100 },
    { title: t.trx.balanceAfter, dataIndex: "balance", align: "right", width: 110 },
    { title: t.common.warehouse, dataIndex: "warehouse_name", width: 140 },
    {
      title: t.trx.createdBy,
      dataIndex: "counterparty",
      responsive: ["lg"],
      render: (v: string | null, row) => v ?? row.reference_no ?? "—",
    },
  ];

  return (
    <>
      <Flex gap={8} wrap style={{ marginBottom: 12 }}>
        <Select
          allowClear
          placeholder={t.stock.filterWarehouse}
          style={{ width: 200 }}
          value={warehouseId}
          onChange={setWarehouseId}
          options={(warehouses ?? []).map((w) => ({ value: w.id, label: w.name }))}
        />
        <DatePicker.RangePicker
          onChange={(dates) =>
            setRange(
              dates?.[0] && dates?.[1]
                ? [dates[0].format("YYYY-MM-DD"), dates[1].format("YYYY-MM-DD")]
                : null,
            )
          }
        />
        {can("report:export") && (
          <ExportButton
            path={`/exports/stock-card/${itemId}`}
            params={params}
            filename={`kartu-stok-${itemId}.xlsx`}
          />
        )}
      </Flex>
      {data && (
        <Alert
          type="info"
          showIcon={false}
          style={{ marginBottom: 12 }}
          message={`${t.item.balanceNow}: ${data.balance}`}
        />
      )}
      <Table<StockCardRow>
        rowKey={(r) => `${r.transaction_id}`}
        columns={columns}
        dataSource={data?.movements}
        loading={isFetching}
        size="small"
        scroll={{ x: "max-content" }}
        pagination={false}
      />
    </>
  );
}

export default function ItemDetailPage() {
  const { id } = useParams();
  const itemId = Number(id);
  const { can } = useAuth();
  const { message } = App.useApp();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const manage = can("item:manage");

  const { data: item, error } = useQuery({
    queryKey: ["item", itemId],
    queryFn: ({ signal }) =>
      api.get<ItemDetailT>(`/items/${itemId}`, { signal }).then((r) => r.data),
  });

  const patch = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api.patch<ItemOut>(`/items/${itemId}`, body),
    onSuccess: () => {
      void message.success(t.master.saved);
      queryClient.invalidateQueries({ queryKey: ["item", itemId] });
      queryClient.invalidateQueries({ queryKey: ["table", "/items"] });
      queryClient.invalidateQueries({ queryKey: ["stock", "low-count"] });
    },
  });

  const remove = useMutation({
    mutationFn: () => api.delete(`/items/${itemId}`),
    onSuccess: () => {
      void message.success(t.master.deleted);
      queryClient.invalidateQueries({ queryKey: ["table", "/items"] });
      navigate("/items");
    },
    onError: (err: unknown) => {
      if (err instanceof ApiError && (err.status === 409 || err.code === "CONFLICT")) {
        void message.warning(t.master.deleteInUse); // FR-ITEM-05
      }
    },
  });

  if (error) {
    return <Alert type="error" message={t.errors.requestFailed} showIcon />;
  }
  if (!item) {
    return (
      <div style={{ display: "flex", justifyContent: "center", padding: 48 }}>
        <Card loading />
      </div>
    );
  }

  const stockColumns: ColumnsType<WarehouseStock> = [
    { title: t.common.warehouse, dataIndex: "warehouse_name" },
    { title: t.common.quantity, dataIndex: "quantity", align: "right", width: 140 },
  ];

  return (
    <>
      <PageHeader
        title={`${item.sku} — ${item.name}`}
        subtitle={item.category.name}
        actions={
          <Space wrap>
            {item.has_photo && (
              <ItemPhotoThumb itemId={item.id} hasPhoto size={120} />
            )}
            {can("stock:view") && can("report:export") && (
              <ExportButton
                path={`/exports/stock-card/${item.id}`}
                filename={`kartu-stok-${item.sku}.xlsx`}
              />
            )}
            {can("stock_in:create") && (
              <Button>
                <Link to="/stock-in/new">{t.nav.stockIn}</Link>
              </Button>
            )}
            {manage && (
              <Button type="primary">
                <Link to={`/items/${item.id}/edit`}>{t.common.edit}</Link>
              </Button>
            )}
          </Space>
        }
      />

      <Card style={{ marginBottom: 16 }}>
        <Descriptions
          size="small"
          column={{ xs: 1, sm: 2, md: 4 }}
          items={[
            { key: "sku", label: t.item.sku, children: item.sku },
            { key: "barcode", label: t.item.barcode, children: item.barcode ?? "—" },
            { key: "unit", label: t.common.unit, children: item.unit },
            {
              key: "status",
              label: t.common.status,
              children: (
                <Tag color={item.is_active ? "green" : "default"}>
                  {item.is_active ? t.common.active : t.common.inactive}
                </Tag>
              ),
            },
            { key: "min", label: t.item.minStock, children: item.min_stock },
            { key: "total", label: t.item.totalStock, children: item.total_stock ?? "0" },
            {
              key: "desc",
              label: t.common.description,
              span: 2,
              children: item.description ?? "—",
            },
          ]}
        />
        {manage && (
          <Space style={{ marginTop: 12 }}>
            <Button
              size="small"
              onClick={() =>
                confirmDialog({
                  title: item.is_active ? t.item.deactivateConfirm : t.item.activateConfirm,
                  onOk: async () => {
                    await patch.mutateAsync({ is_active: !item.is_active });
                  },
                })
              }
            >
              {item.is_active ? t.master.deactivate : t.master.activate}
            </Button>
            <Button
              size="small"
              danger
              onClick={() =>
                confirmDialog({
                  title: t.master.deleteTitle,
                  content: `${item.sku} — ${item.name}`,
                  danger: true,
                  onOk: async () => {
                    await remove.mutateAsync();
                  },
                })
              }
            >
              {t.common.delete}
            </Button>
          </Space>
        )}
      </Card>

      <Card style={{ marginBottom: 16 }}>
        <Flex justify="space-between" wrap gap={8}>
          <strong>{t.item.stockPerWarehouse}</strong>
        </Flex>
        <Table
          rowKey={(r) => String(r.warehouse_id)}
          columns={stockColumns}
          dataSource={item.stock_by_warehouse}
          pagination={false}
          size="small"
          locale={{ emptyText: t.item.noWarehouseStock }}
          style={{ marginTop: 8 }}
        />
      </Card>

      <Card>
        <Tabs
          items={[
            {
              key: "movements",
              label: t.item.recentMovements,
              children: (
                <Table<MovementOut>
                  rowKey={(r) => `${r.transaction_id}-${r.warehouse_name}`}
                  columns={movementsColumns()}
                  dataSource={item.recent_movements}
                  size="small"
                  pagination={false}
                  scroll={{ x: "max-content" }}
                />
              ),
            },
            {
              key: "stock-card",
              label: t.item.stockCard,
              children: <StockCardTab itemId={itemId} />,
            },
          ]}
        />
      </Card>
    </>
  );
}
