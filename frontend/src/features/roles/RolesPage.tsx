/**
 * Roles screen (T-714): role list plus a permission matrix editor
 * (FR-USER-05/06/07). Admin is system-owned and immutable; the backend
 * enforces the rest, the UI mirrors it with disabled controls.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { PlusOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { App, Alert, Button, Card, Checkbox, Flex, List, Space, Tag, Typography } from "antd";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { api } from "../../api/client";
import type { PermissionOut, RoleOut } from "../../api/types";
import { confirmDialog } from "../../components/ConfirmDialog";
import { ConfirmModal } from "../../components/ConfirmModal";
import { PageHeader } from "../../components/PageHeader";
import { RhfTextarea, RhfTextField } from "../../components/RhfField";
import { t } from "../../lib/locale";

const roleSchema = z.object({
  name: z.string().min(1, { message: t.validation.required }).max(100),
  description: z.string().max(500).optional(),
});
type RoleFormValues = z.infer<typeof roleSchema>;

/** Group permission codes by their resource prefix for a readable matrix. */
function groupOf(code: string): string {
  return code.split(":")[0];
}

export default function RolesPage() {
  const { message } = App.useApp();
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [draft, setDraft] = useState<Set<string>>(new Set());
  const [modal, setModal] = useState<{ open: boolean; record: RoleOut | null }>({
    open: false,
    record: null,
  });

  const { data: roles } = useQuery({
    queryKey: ["roles"],
    queryFn: ({ signal }) =>
      api.get<{ items: RoleOut[] }>("/roles", { signal }).then((r) => r.data.items),
  });

  const { data: permissions } = useQuery({
    queryKey: ["permissions"],
    queryFn: ({ signal }) =>
      api.get<PermissionOut[]>("/permissions", { signal }).then((r) => r.data),
    staleTime: 600_000,
  });

  const selected = (roles ?? []).find((r) => r.id === selectedId) ?? null;
  const adminImmutable = selected !== null && selected.is_system && selected.name === "Admin";

  // Re-seed the draft whenever another role is picked.
  useEffect(() => {
    setDraft(new Set(selected?.permissions ?? []));
  }, [selected?.id, selected?.permissions]);

  const saveMatrix = useMutation({
    mutationFn: () => api.patch<RoleOut>(`/roles/${selected?.id}`, { permission_codes: [...draft] }),
    onSuccess: () => {
      void message.success(t.role.matrixSaved);
      queryClient.invalidateQueries({ queryKey: ["roles"] });
    },
  });

  const { control, handleSubmit, reset } = useForm<RoleFormValues>({
    resolver: zodResolver(roleSchema),
    defaultValues: { name: "", description: "" },
  });

  const saveRole = useMutation({
    mutationFn: (values: RoleFormValues) =>
      modal.record
        ? api.patch<RoleOut>(`/roles/${modal.record.id}`, {
            name: values.name.trim(),
            description: values.description?.trim() || null,
          })
        : api.post<RoleOut>("/roles", {
            name: values.name.trim(),
            description: values.description?.trim() || null,
            permission_codes: [],
          }),
    onSuccess: (r) => {
      void message.success(t.master.saved);
      queryClient.invalidateQueries({ queryKey: ["roles"] });
      setSelectedId(r.data.id);
      reset();
      setModal({ open: false, record: null });
    },
  });

  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/roles/${id}`),
    onSuccess: () => {
      void message.success(t.master.deleted);
      setSelectedId(null);
      queryClient.invalidateQueries({ queryKey: ["roles"] });
    },
  });

  const groups = new Map<string, PermissionOut[]>();
  for (const p of permissions ?? []) {
    const g = groupOf(p.code);
    if (!groups.has(g)) groups.set(g, []);
    groups.get(g)!.push(p);
  }

  return (
    <>
      <PageHeader
        title={t.role.listTitle}
        actions={
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setModal({ open: true, record: null })}>
            {t.role.createTitle}
          </Button>
        }
      />
      <Flex gap={16} align="flex-start" wrap>
        <Card size="small" style={{ flex: "1 1 320px", maxWidth: 460 }}>
          <List
            dataSource={roles ?? []}
            rowKey="id"
            renderItem={(r) => (
              <List.Item
                style={{
                  cursor: "pointer",
                  background: r.id === selectedId ? "#e6f4ff" : undefined,
                  paddingInline: 12,
                }}
                onClick={() => setSelectedId(r.id)}
                actions={[
                  <Button
                    key="edit"
                    size="small"
                    type="link"
                    onClick={(e) => {
                      e.stopPropagation();
                      setModal({ open: true, record: r });
                    }}
                  >
                    {t.common.edit}
                  </Button>,
                  ...(r.is_system
                    ? []
                    : [
                        <Button
                          key="del"
                          size="small"
                          type="link"
                          danger
                          onClick={(e) => {
                            e.stopPropagation();
                            confirmDialog({
                              title: t.role.deleteConfirm,
                              content: r.name,
                              danger: true,
                              onOk: async () => {
                                await remove.mutateAsync(r.id);
                              },
                            });
                          }}
                        >
                          {t.common.delete}
                        </Button>,
                      ]),
                ]}
              >
                <Space>
                  <Typography.Text strong>{r.name}</Typography.Text>
                  {r.is_system && <Tag>{t.role.system}</Tag>}
                  <Typography.Text type="secondary">
                    {t.role.permissionCount(r.permissions.length)}
                  </Typography.Text>
                </Space>
              </List.Item>
            )}
          />
        </Card>

        <Card
          size="small"
          title={selected ? `${t.role.permissions} — ${selected.name}` : t.role.pickRole}
          style={{ flex: "2 1 480px" }}
          extra={
            selected && !adminImmutable ? (
              <Button
                type="primary"
                size="small"
                disabled={sameSet(draft, selected?.permissions ?? [])}
                loading={saveMatrix.isPending}
                onClick={() => saveMatrix.mutate()}
              >
                {t.role.saveMatrix}
              </Button>
            ) : undefined
          }
        >
          {!selected && <Typography.Text type="secondary">{t.role.pickRole}</Typography.Text>}
          {adminImmutable && <Alert type="info" showIcon message={t.role.systemHint} />}
          {selected && !adminImmutable && (
            <Flex vertical gap={16}>
              {[...groups.entries()].map(([group, perms]) => (
                <div key={group}>
                  <Typography.Text strong style={{ display: "block", marginBottom: 4 }}>
                    {group}
                  </Typography.Text>
                  <Flex vertical gap={2}>
                    {perms.map((p) => (
                      <Checkbox
                        key={p.code}
                        checked={draft.has(p.code)}
                        onChange={(e) =>
                          setDraft((prev) => {
                            const next = new Set(prev);
                            if (e.target.checked) next.add(p.code);
                            else next.delete(p.code);
                            return next;
                          })
                        }
                      >
                        <code>{p.code}</code>{" "}
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          {p.description}
                        </Typography.Text>
                      </Checkbox>
                    ))}
                  </Flex>
                </div>
              ))}
            </Flex>
          )}
        </Card>
      </Flex>

      <ConfirmModal
        open={modal.open}
        title={modal.record ? t.role.editTitle : t.role.createTitle}
        okText={t.common.save}
        loading={saveRole.isPending}
        onOk={handleSubmit((v) => saveRole.mutate(v))}
        onCancel={() => {
          reset();
          setModal({ open: false, record: null });
        }}
      >
        <RhfTextField control={control} name="name" label={t.common.name} />
        <RhfTextarea control={control} name="description" label={t.common.description} />
      </ConfirmModal>
    </>
  );
}

function sameSet(a: Set<string>, b: string[]): boolean {
  if (a.size !== b.length) return false;
  return b.every((x) => a.has(x));
}
