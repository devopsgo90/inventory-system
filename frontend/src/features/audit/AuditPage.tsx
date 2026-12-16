/**
 * Audit log screen (T-715): filterable browsing of who-did-what-when
 * (FR-AUD-02). Filters sync to the URL; the changes blob renders in a
 * popover for the exact detail.
 */
import { Popover, DatePicker, Flex, Input, Select, Tag, Typography } from "antd";
import dayjs from "dayjs";
import { Link } from "react-router-dom";
import { DataTable, type DataTableColumns } from "../../components/DataTable";
import { PageHeader } from "../../components/PageHeader";
import type { AuditLogRow } from "../../api/types";
import { t } from "../../lib/locale";
import { useUrlParam } from "../../lib/urlState";

const ACTIONS = [
  "login_success",
  "login_failure",
  "logout",
  "refresh_reuse",
  "password_change",
  "user_reset_password",
  "user_create",
  "user_update",
  "role_create",
  "role_update",
  "role_delete",
  "category_create",
  "category_update",
  "category_delete",
  "warehouse_create",
  "warehouse_update",
  "warehouse_delete",
  "item_create",
  "item_update",
  "item_delete",
  "transaction_post",
  "transaction_void",
];

const ENTITIES = ["user", "role", "item", "category", "warehouse", "transaction"];

const DANGER_ACTIONS = new Set(["login_failure", "refresh_reuse", "transaction_void"]);

export default function AuditPage() {
  const [userId, setUserId] = useUrlParam("user_id");
  const [action, setAction] = useUrlParam("action");
  const [entity, setEntity] = useUrlParam("entity_type");
  const [dateFrom, setDateFrom] = useUrlParam("date_from");
  const [dateTo, setDateTo] = useUrlParam("date_to");
  const hasRange = dateFrom !== "" && dateTo !== "";

  const columns: DataTableColumns<AuditLogRow> = [
    {
      title: t.audit.time,
      dataIndex: "created_at",
      width: 180,
      render: (v: string) => new Date(v).toLocaleString("id-ID"),
    },
    {
      title: t.audit.actor,
      dataIndex: "username",
      width: 150,
      render: (v: string | null) => v ?? t.audit.anonymous,
    },
    {
      title: t.audit.action,
      dataIndex: "action",
      width: 170,
      render: (v: string) => (
        <Tag color={DANGER_ACTIONS.has(v) ? "red" : undefined}>{v}</Tag>
      ),
    },
    { title: t.audit.entity, dataIndex: "entity_type", width: 130, responsive: ["md"] },
    {
      title: "ID",
      dataIndex: "entity_id",
      width: 80,
      responsive: ["md"],
      render: (v: number | null, row) => {
        const to = row.entity_type === "user" && v ? `/users` : null;
        return to ? <Link to={to}>{v}</Link> : v ?? "—";
      },
    },
    {
      title: t.audit.changesLabel,
      dataIndex: "changes",
      render: (v: Record<string, unknown> | null) =>
        v ? (
          <Popover
            trigger="click"
            content={
              <pre style={{ margin: 0, maxWidth: 480, overflow: "auto" }}>
                {JSON.stringify(v, null, 2)}
              </pre>
            }
          >
            <Typography.Link>{t.audit.changesLabel}</Typography.Link>
          </Popover>
        ) : (
          "—"
        ),
    },
    { title: "IP", dataIndex: "ip_address", width: 130, responsive: ["xl"] },
  ];

  return (
    <>
      <PageHeader title={t.audit.title} />
      <DataTable<AuditLogRow>
        endpoint="/audit-logs"
        columns={columns}
        rowKey={(r) => String(r.id)}
        params={{
          user_id: userId || undefined,
          action: action || undefined,
          entity_type: entity || undefined,
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
        }}
        toolbar={
          <Flex gap={8} style={{ marginBottom: 12 }} wrap>
            <Input.Search
              allowClear
              placeholder={t.audit.userIdLabel}
              defaultValue={userId}
              onSearch={(v) => setUserId(/^\d+$/.test(v.trim()) ? v.trim() : "")}
              style={{ width: 150 }}
            />
            <Select
              allowClear
              showSearch
              placeholder={t.audit.filterAction}
              value={action || undefined}
              onChange={(v) => setAction(v ?? "")}
              style={{ width: 200 }}
              options={ACTIONS.map((a) => ({ value: a, label: a }))}
            />
            <Select
              allowClear
              placeholder={t.audit.filterEntity}
              value={entity || undefined}
              onChange={(v) => setEntity(v ?? "")}
              style={{ width: 160 }}
              options={ENTITIES.map((e) => ({ value: e, label: e }))}
            />
            <DatePicker.RangePicker
              value={hasRange ? [dayjs(dateFrom), dayjs(dateTo)] : null}
              allowClear
              onChange={(dates) => {
                setDateFrom(dates?.[0]?.format("YYYY-MM-DD") ?? "");
                setDateTo(dates?.[1]?.format("YYYY-MM-DD") ?? "");
              }}
            />
          </Flex>
        }
      />
    </>
  );
}
