/**
 * Users screen (T-713): table with search/role filters, create/edit
 * drawer, reset password, activate/deactivate (FR-USER-*). The backend
 * keeps the last-active-admin guard; server errors surface via the
 * shared notification bridge, field errors on the form.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { PlusOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { App, Button, Drawer, Flex, Input, Select, Space, Tag } from "antd";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { api, ApiError } from "../../api/client";
import type { RoleOut, UserOut } from "../../api/types";
import { ConfirmModal } from "../../components/ConfirmModal";
import { DataTable, type DataTableColumns } from "../../components/DataTable";
import { PageHeader } from "../../components/PageHeader";
import { RhfSelect, RhfTextField } from "../../components/RhfField";
import { useAuth } from "../auth/authContext";
import { t } from "../../lib/locale";
import { useUrlParam } from "../../lib/urlState";

const userSchema = z.object({
  username: z
    .string()
    .min(3, { message: t.validation.minLength(3) })
    .regex(/^[a-z0-9][a-z0-9._-]{2,49}$/, { message: t.validation.usernamePattern }),
  full_name: z.string().min(1, { message: t.validation.required }).max(150),
  email: z
    .string()
    .max(254)
    .optional()
    .refine((v) => !v || /^[^@\s]{1,64}@[^@\s.]+(\.[^@\s.]+)+$/.test(v), {
      message: t.validation.emailInvalid,
    }),
  password: z.string().min(10, { message: t.auth.passwordRule }).max(128),
  role_id: z
    .number({ message: t.validation.required })
    .int()
    .min(1, { message: t.validation.required }),
});

type UserFormValues = z.infer<typeof userSchema>;

function fmtDateTime(v: string | null): string {
  return v ? new Date(v).toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" }) : "—";
}

function UserDrawer({
  open,
  record,
  onClose,
  roles,
}: {
  open: boolean;
  record: UserOut | null;
  onClose: () => void;
  roles: RoleOut[];
}) {
  const queryClient = useQueryClient();
  const { message } = App.useApp();
  const editing = record !== null;
  const { control, handleSubmit, setError } = useForm<UserFormValues>({
    resolver: zodResolver(userSchema),
    defaultValues: {
      username: record?.username ?? "",
      full_name: record?.full_name ?? "",
      email: record?.email ?? "",
      password: "",
      role_id: record?.role.id ?? 0,
    },
  });

  const save = useMutation({
    mutationFn: (values: UserFormValues) =>
      editing
        ? api.patch<UserOut>(`/users/${record.id}`, {
            full_name: values.full_name.trim(),
            email: values.email?.trim() || null,
            role_id: values.role_id,
          })
        : api.post<UserOut>("/users", {
            username: values.username,
            full_name: values.full_name.trim(),
            email: values.email?.trim() || null,
            password: values.password,
            role_id: values.role_id,
          }),
    onSuccess: () => {
      void message.success(editing ? t.master.saved : t.user.created);
      queryClient.invalidateQueries({ queryKey: ["table", "/users"] });
      onClose();
    },
    onError: (err: unknown) => {
      if (err instanceof ApiError) {
        for (const [field, msg] of Object.entries(err.fieldErrors)) {
          if (field in emptyTargets) setError(field as keyof UserFormValues, { message: msg });
        }
      }
    },
  });

  return (
    <Drawer
      open={open}
      title={editing ? t.user.editTitle : t.user.createTitle}
      onClose={onClose}
      width={420}
      destroyOnHidden
      extra={
        <Space>
          <Button onClick={onClose}>{t.common.cancel}</Button>
          <Button type="primary" loading={save.isPending} onClick={handleSubmit((v) => save.mutate(v))}>
            {t.common.save}
          </Button>
        </Space>
      }
    >
      <div style={{ display: "grid", gap: 12 }}>
        <RhfTextField control={control} name="username" label={t.auth.username} disabled={editing} />
        <RhfTextField control={control} name="full_name" label={t.user.fullName} />
        <RhfTextField control={control} name="email" label={t.user.email} />
        {!editing && (
          <RhfTextField
            control={control}
            name="password"
            label={t.auth.password}
            password
            helpOverride={t.auth.passwordRule}
          />
        )}
        <RhfSelect
          control={control}
          name="role_id"
          label={t.user.role}
          options={roles.map((r) => ({ value: r.id, label: r.name }))}
        />
      </div>
    </Drawer>
  );
}

const emptyTargets: Record<string, true> = {
  username: true,
  full_name: true,
  email: true,
  password: true,
  role_id: true,
};

function ResetPasswordModal({
  user,
  onClose,
}: {
  user: UserOut | null;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const { message } = App.useApp();
  const [pw, setPw] = useState("");
  const reset = useMutation({
    mutationFn: () => api.post(`/users/${user?.id}/reset-password`, { password: pw }),
    onSuccess: () => {
      void message.success(t.user.resetDone);
      queryClient.invalidateQueries({ queryKey: ["table", "/users"] });
      setPw("");
      onClose();
    },
  });
  return (
    <ConfirmModal
      open={user !== null}
      title={t.user.resetPasswordTitle(user?.username ?? "")}
      okText={t.common.save}
      loading={reset.isPending}
      disabledOk={pw.length < 10}
      onOk={() => reset.mutate()}
      onCancel={() => onClose()}
    >
      <p style={{ marginTop: 0 }}>{t.auth.passwordRule}</p>
      <Input.Password value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="new-password" />
    </ConfirmModal>
  );
}

export default function UsersPage() {
  const { user: me } = useAuth();
  const { message } = App.useApp();
  const queryClient = useQueryClient();
  const [search, setSearch] = useUrlParam("search");
  const [roleId, setRoleId] = useUrlParam("role_id");
  const [active, setActive] = useUrlParam("active");
  const [drawer, setDrawer] = useState<{ open: boolean; record: UserOut | null }>({
    open: false,
    record: null,
  });
  const [resetFor, setResetFor] = useState<UserOut | null>(null);

  const { data: roles } = useQuery({
    queryKey: ["roles"],
    queryFn: ({ signal }) =>
      api
        .get<{ items: RoleOut[] }>("/roles", { signal })
        .then((r) => r.data.items),
    staleTime: 120_000,
  });

  const patch = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Record<string, unknown> }) =>
      api.patch<UserOut>(`/users/${id}`, body),
    onSuccess: () => {
      void message.success(t.master.saved);
      queryClient.invalidateQueries({ queryKey: ["table", "/users"] });
    },
  });

  const columns: DataTableColumns<UserOut> = [
    { title: t.auth.username, dataIndex: "username", sorter: true, width: 160 },
    { title: t.user.fullName, dataIndex: "full_name", sorter: true },
    { title: t.user.email, dataIndex: "email", responsive: ["lg"], render: (v: string | null) => v ?? "—" },
    { title: t.user.role, dataIndex: ["role", "name"], width: 120 },
    {
      title: t.common.status,
      dataIndex: "is_active",
      width: 110,
      render: (v: boolean, row) => (
        <Space size={4}>
          <Tag color={v ? "green" : "default"}>{v ? t.common.active : t.common.inactive}</Tag>
          {row.must_change_password && <Tag color="orange">{t.user.mustChange}</Tag>}
        </Space>
      ),
    },
    {
      title: t.user.lastLogin,
      dataIndex: "last_login_at",
      width: 170,
      responsive: ["xl"],
      render: fmtDateTime,
    },
    {
      title: t.common.actions,
      key: "actions",
      width: 260,
      render: (_: unknown, row: UserOut) => (
        <Space size={4}>
          <Button size="small" type="link" onClick={() => setDrawer({ open: true, record: row })}>
            {t.common.edit}
          </Button>
          <Button size="small" type="link" onClick={() => setResetFor(row)}>
            {t.user.resetPassword}
          </Button>
          <Button
            size="small"
            type="link"
            disabled={row.id === me?.id}
            onClick={() =>
              patch.mutate({
                id: row.id,
                body: {
                  is_active: !row.is_active,
                },
              })
            }
          >
            {row.is_active ? t.master.deactivate : t.master.activate}
          </Button>
        </Space>
      ),
    },
  ];

  return (
    <>
      <PageHeader
        title={t.user.listTitle}
        actions={
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setDrawer({ open: true, record: null })}>
            {t.user.createTitle}
          </Button>
        }
      />
      <DataTable<UserOut>
        endpoint="/users"
        columns={columns}
        rowKey={(r) => String(r.id)}
        params={{
          search: search || undefined,
          role_id: roleId || undefined,
          active: active || undefined,
        }}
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
              placeholder={t.user.filterRole}
              value={roleId || undefined}
              onChange={(v) => setRoleId(v ?? "")}
              style={{ width: 160 }}
              options={(roles ?? []).map((r) => ({ value: String(r.id), label: r.name }))}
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
      <UserDrawer
        key={drawer.record?.id ?? "new"}
        open={drawer.open}
        record={drawer.record}
        roles={roles ?? []}
        onClose={() => setDrawer({ open: false, record: null })}
      />
      <ResetPasswordModal user={resetFor} onClose={() => setResetFor(null)} />
    </>
  );
}
