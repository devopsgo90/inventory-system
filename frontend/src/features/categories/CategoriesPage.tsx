/**
 * Categories screen (T-701): paged table with search/active filters,
 * create/edit modal, deactivate (FR-CAT-02) and guarded delete (FR-CAT-03).
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { PlusOutlined } from "@ant-design/icons";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { App, Button, Flex, Input, Select, Space, Tag } from "antd";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { api, ApiError } from "../../api/client";
import type { CategoryOut } from "../../api/types";
import { confirmDialog } from "../../components/ConfirmDialog";
import { ConfirmModal } from "../../components/ConfirmModal";
import { DataTable, type DataTableColumns } from "../../components/DataTable";
import { PageHeader } from "../../components/PageHeader";
import { RhfTextarea, RhfTextField } from "../../components/RhfField";
import { useAuth } from "../auth/authContext";
import { t } from "../../lib/locale";
import { useUrlParam } from "../../lib/urlState";

const codePattern = /^[A-Za-z0-9][A-Za-z0-9._-]*$/;

const categorySchema = z.object({
  code: z
    .string()
    .min(1, t.validation.required)
    .max(30)
    .regex(codePattern, t.validation.codePattern),
  name: z.string().min(1, t.validation.required).max(100),
  description: z.string().max(500).optional(),
});

type CategoryForm = z.infer<typeof categorySchema>;

const emptyForm: CategoryForm = { code: "", name: "", description: "" };

function CategoryModal({
  open,
  record,
  onClose,
}: {
  open: boolean;
  record: CategoryOut | null;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const { message } = App.useApp();
  const editing = record !== null;
  const { control, handleSubmit, setError } = useForm<CategoryForm>({
    resolver: zodResolver(categorySchema),
    defaultValues: editing
      ? {
          code: record.code,
          name: record.name,
          description: record.description ?? undefined,
        }
      : emptyForm,
  });

  const save = useMutation({
    mutationFn: (values: CategoryForm) =>
      editing
        ? api.patch<CategoryOut>(`/categories/${record.id}`, {
            name: values.name,
            description: values.description?.trim() || null,
          })
        : api.post<CategoryOut>("/categories", {
            code: values.code,
            name: values.name,
            description: values.description?.trim() || null,
          }),
    onSuccess: () => {
      void message.success(editing ? t.master.saved : t.master.created);
      queryClient.invalidateQueries({ queryKey: ["table", "/categories"] });
      onClose();
    },
    onError: (err: unknown) => {
      if (err instanceof ApiError && err.fieldErrors) {
        for (const [field, msg] of Object.entries(err.fieldErrors)) {
          if (field === "code" || field === "name" || field === "description") {
            setError(field as keyof CategoryForm, { message: msg });
          }
        }
      }
    },
  });

  return (
    <ConfirmModal
      open={open}
      title={editing ? t.master.editCategory : t.master.createCategory}
      okText={t.common.save}
      loading={save.isPending}
      onOk={handleSubmit((v) => save.mutate(v))}
      onCancel={onClose}
    >
      <RhfTextField
        control={control}
        name="code"
        label={t.common.code}
        // CategoryPatch has no code field: code is immutable (FR-CAT-01).
        disabled={editing}
      />
      <RhfTextField control={control} name="name" label={t.common.name} />
      <RhfTextarea control={control} name="description" label={t.common.description} />
    </ConfirmModal>
  );
}

export default function CategoriesPage() {
  const { can } = useAuth();
  const { message } = App.useApp();
  const queryClient = useQueryClient();
  const manage = can("category:manage");
  const [search, setSearch] = useUrlParam("search");
  const [active, setActive] = useUrlParam("active");
  const [modal, setModal] = useState<{ open: boolean; record: CategoryOut | null }>({
    open: false,
    record: null,
  });

  const patch = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Record<string, unknown> }) =>
      api.patch<CategoryOut>(`/categories/${id}`, body),
    onSuccess: () => {
      void message.success(t.master.saved);
      queryClient.invalidateQueries({ queryKey: ["table", "/categories"] });
    },
  });

  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/categories/${id}`),
    onSuccess: () => {
      void message.success(t.master.deleted);
      queryClient.invalidateQueries({ queryKey: ["table", "/categories"] });
    },
    onError: (err: unknown) => {
      // FR-CAT-03: in-use categories are protected by the backend.
      if (err instanceof ApiError && (err.status === 409 || err.code === "CONFLICT")) {
        void message.warning(t.master.deleteInUse);
      }
    },
  });

  const columns: DataTableColumns<CategoryOut> = [
    { title: t.common.code, dataIndex: "code", sorter: true, width: 140 },
    { title: t.common.name, dataIndex: "name", sorter: true },
    {
      title: t.common.description,
      dataIndex: "description",
      ellipsis: true,
      responsive: ["lg"],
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
            width: 220,
            render: (_: unknown, row: CategoryOut) => (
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
        title={t.nav.categories}
        actions={
          manage ? (
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => setModal({ open: true, record: null })}
            >
              {t.master.createCategory}
            </Button>
          ) : undefined
        }
      />
      <DataTable<CategoryOut>
        endpoint="/categories"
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
      <CategoryModal
        key={modal.record?.id ?? "new"}
        open={modal.open}
        record={modal.record}
        onClose={() => setModal({ open: false, record: null })}
      />
    </>
  );
}
