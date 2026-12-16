/**
 * Warehouses screens (T-702): paged list with create/edit modal and
 * deactivate (FR-WH-02), guarded delete (FR-WH-03), plus the detail page
 * showing current stock of that warehouse (FR-WH-04).
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { PlusOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { App, Button, Descriptions, Flex, Input, Select, Space, Tag, Typography } from "antd";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { api, ApiError } from "../../api/client";
import type { StockRow, WarehouseOut } from "../../api/types";
import { confirmDialog } from "../../components/ConfirmDialog";
import { ConfirmModal } from "../../components/ConfirmModal";
import { DataTable, type DataTableColumns } from "../../components/DataTable";
import { ExportButton } from "../../components/ExportButton";
import { PageHeader } from "../../components/PageHeader";
import { RhfTextarea, RhfTextField } from "../../components/RhfField";
import { useAuth } from "../auth/authContext";
import { t } from "../../lib/locale";
import { useUrlParam } from "../../lib/urlState";

const codePattern = /^[A-Za-z0-9][A-Za-z0-9._-]*$/;

const warehouseSchema = z.object({
  code: z
    .string()
    .min(1, t.validation.required)
    .max(30)
    .regex(codePattern, t.validation.codePattern),
  name: z.string().min(1, t.validation.required).max(100),
  address: z.string().max(500).optional(),
});

type WarehouseForm = z.infer<typeof warehouseSchema>;

const emptyForm: WarehouseForm = { code: "", name: "", address: "" };

export function WarehouseModal({
  open,
  record,
  onClose,
}: {
  open: boolean;
  record: WarehouseOut | null;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const { message } = App.useApp();
  const editing = record !== null;
  const { control, handleSubmit, setError, reset } = useForm<WarehouseForm>({
    resolver: zodResolver(warehouseSchema),
    defaultValues: editing
      ? {
          code: record.code,
          name: record.name,
          address: record.address ?? undefined,
        }
      : emptyForm,
  });

  const save = useMutation({
    mutationFn: (values: WarehouseForm) =>
      editing
        ? api.patch<WarehouseOut>(`/warehouses/${record.id}`, {
            name: values.name,
            address: values.address?.trim() || null,
          })
        : api.post<WarehouseOut>("/warehouses", {
            code: values.code,
            name: values.name,
            address: values.address?.trim() || null,
          }),
    onSuccess: () => {
      void message.success(editing ? t.master.saved : t.master.created);
      queryClient.invalidateQueries({ queryKey: ["table", "/warehouses"] });
      reset();
      onClose();
    },
    onError: (err: unknown) => {
      if (err instanceof ApiError) {
        for (const [field, msg] of Object.entries(err.fieldErrors)) {
          if (field === "code" || field === "name" || field === "address") {
            setError(field as keyof WarehouseForm, { message: msg });
          }
        }
      }
    },
  });

  return (
    <ConfirmModal
      open={open}
      title={editing ? t.master.editWarehouse : t.master.createWarehouse}
      okText={t.common.save}
      loading={save.isPending}
      onOk={handleSubmit((v) => save.mutate(v))}
      onCancel={() => {
        reset();
        onClose();
      }}
    >
      <RhfTextField control={control} name="code" label={t.common.code} disabled={editing} />
      <RhfTextField control={control} name="name" label={t.common.name} />
      <RhfTextarea control={control} name="address" label={t.master.address} />
    </ConfirmModal>
  );
}

export default function WarehousesPage() {
  const { can } = useAuth();
  const { message } = App.useApp();
  const queryClient = useQueryClient();
  const manage = can("warehouse:manage");
  const [search, setSearch] = useUrlParam("search");
  const [active, setActive] = useUrlParam("active");
  const [modal, setModal] = useState<{ open: boolean; record: WarehouseOut | null }>({
    open: false,
    record: null,
  });

  const patch = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Record<string, unknown> }) =>
      api.patch<WarehouseOut>(`/warehouses/${id}`, body),
    onSuccess: () => {
      void message.success(t.master.saved);
      queryClient.invalidateQueries({ queryKey: ["table", "/warehouses"] });
    },
  });

  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/warehouses/${id}`),
    onSuccess: () => {
      void message.success(t.master.deleted);
      queryClient.invalidateQueries({ queryKey: ["table", "/warehouses"] });
    },
    onError: (err: unknown) => {
      if (err instanceof ApiError && (err.status === 409 || err.code === "CONFLICT")) {
        void message.warning(t.master.deleteInUse);
      }
    },
  });

  const columns: DataTableColumns<WarehouseOut> = [
    { title: t.common.code, dataIndex: "code", sorter: true, width: 140 },
    {
      title: t.common.name,
      dataIndex: "name",
      sorter: true,
      render: (v: string, row) => <Link to={`/warehouses/${row.id}`}>{v}</Link>,
    },
    { title: t.master.address, dataIndex: "address", ellipsis: true, responsive: ["lg"] },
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
            width: 220,
            render: (_: unknown, row: WarehouseOut) => (
              <Space size={4}>
                <Button
                  size="small"
                  type="link"
                  onClick={() => setModal({ open: true, record: row })}
                >
                  {t.common.edit}
                </Button>
                <Button
                  size="small"
                  type="link"
                  onClick={() =>
                    patch.mutate({ id: row.id, body: { is_active: !row.is_active } })
                  }
                >
                  {row.is_active ? t.master.deactivate : t.master.activate}
                </Button>
                <Button
                  size="small"
                  type="link"
                  danger
                  onClick={() =>
                    confirmDialog({
                      title: t.master.deleteTitle,
                      content: `${row.code} — ${row.name}`,
                      danger: true,
                      onOk: async () => {
                        await remove.mutateAsync(row.id);
                      },
                    })
                  }
                >
                  {t.common.delete}
                </Button>
              </Space>
            ),
          },
        ]
      : []),
  ];

  return (
    <>
      <PageHeader
        title={t.nav.warehouses}
        actions={
          manage ? (
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => setModal({ open: true, record: null })}
            >
              {t.master.createWarehouse}
            </Button>
          ) : undefined
        }
      />
      <DataTable<WarehouseOut>
        endpoint="/warehouses"
        columns={columns}
        rowKey={(r) => String(r.id)}
        params={{ search: search || undefined, active: active || undefined }}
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
              placeholder={t.common.status}
              value={active || undefined}
              onChange={(v) => setActive(v ?? "")}
              style={{ width: 140 }}
              options={[
                { value: "true", label: t.common.active },
                { value: "false", label: t.common.inactive },
              ]}
            />
          </Flex>
        }
      />
      <WarehouseModal
        key={modal.record?.id ?? "new"}
        open={modal.open}
        record={modal.record}
        onClose={() => setModal({ open: false, record: null })}
      />
    </>
  );
}

/** /warehouses/:id — detail + stock grid (FR-WH-04). */
export function WarehouseDetailPage() {
  const { id } = useParams();
  const { can } = useAuth();
  const manage = can("warehouse:manage");
  const [modal, setModal] = useState(false);
  const whId = Number(id);

  const { data: warehouse } = useQuery({
    queryKey: ["warehouse", whId],
    queryFn: ({ signal }) =>
      api.get<WarehouseOut>(`/warehouses/${whId}`, { signal }).then((r) => r.data),
  });

  const columns: DataTableColumns<StockRow> = [
    { title: t.item.sku, dataIndex: "sku", width: 150 },
    { title: t.common.item, dataIndex: "item_name" },
    { title: t.common.quantity, dataIndex: "quantity", align: "right", width: 120 },
    { title: t.common.unit, dataIndex: "unit", width: 90 },
  ];

  return (
    <>
      <PageHeader
        title={
          <>
            {t.master.warehouseDetail}
            {warehouse ? ` — ${warehouse.name}` : ""}
          </>
        }
        actions={
          <Flex gap={8}>
            {can("report:export") && (
              <ExportButton
                path="/exports/stock"
                params={{ warehouse_id: whId }}
                filename={`stok-gudang-${whId}.xlsx`}
              />
            )}
            {manage && (
              <Button type="primary" onClick={() => setModal(true)}>
                {t.common.edit}
              </Button>
            )}
          </Flex>
        }
      />
      {warehouse && (
        <Descriptions
          size="small"
          column={{ xs: 1, sm: 2, md: 3 }}
          style={{ marginBottom: 16 }}
          items={[
            { key: "code", label: t.common.code, children: warehouse.code },
            {
              key: "status",
              label: t.common.status,
              children: (
                <Tag color={warehouse.is_active ? "green" : "default"}>
                  {warehouse.is_active ? t.common.active : t.common.inactive}
                </Tag>
              ),
            },
            { key: "address", label: t.master.address, children: warehouse.address ?? "—" },
          ]}
        />
      )}
      <DataTable
        endpoint="/stock"
        columns={columns}
        rowKey={(r) => `${r.item_id}-${r.warehouse_id}`}
        params={{ warehouse_id: whId }}
        extraKey={[whId]}
        toolbar={
          <Typography.Text type="secondary">{t.master.stockHere}</Typography.Text>
        }
      />
      <WarehouseModal
        key={`detail-${warehouse?.id ?? "pending"}`}
        open={modal && warehouse !== undefined}
        record={warehouse ?? null}
        onClose={() => setModal(false)}
      />
    </>
  );
}
