/**
 * Transaction detail (T-709): full header + lines (FR-HIST-02), void
 * details when voided, and the void action with a mandatory reason
 * (FR-TRX-08) gated by transaction:void.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { App, Button, Card, Descriptions, Input, Table, Tag } from "antd";
import type { ColumnsType } from "antd/es/table/interface";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../../api/client";
import type { LineOut, TransactionOut } from "../../api/types";
import { ConfirmModal } from "../../components/ConfirmModal";
import { PageHeader } from "../../components/PageHeader";
import { useAuth } from "../auth/authContext";
import { t } from "../../lib/locale";

const lineColumns: ColumnsType<LineOut> = [
  { title: t.trx.lineNo, dataIndex: "line_no", width: 60 },
  {
    title: t.common.item,
    dataIndex: "item_name",
    render: (v: string, row) => <Link to={`/items/${row.item_id}`}>{v}</Link>,
  },
  { title: t.item.sku, dataIndex: "sku", width: 140 },
  { title: t.common.quantity, dataIndex: "quantity", align: "right", width: 110 },
  { title: t.common.unit, dataIndex: "unit", width: 80 },
  { title: t.trx.balanceAfter, dataIndex: "balance_after", align: "right", width: 120 },
  { title: t.trx.notes, dataIndex: "notes", responsive: ["lg"] },
];

export default function TransactionDetailPage() {
  const { id } = useParams();
  const trxId = Number(id);
  const { can } = useAuth();
  const { message } = App.useApp();
  const queryClient = useQueryClient();
  const [voidOpen, setVoidOpen] = useState(false);
  const [reason, setReason] = useState("");

  const { data: trx, isPending } = useQuery({
    queryKey: ["transaction", trxId],
    queryFn: ({ signal }) =>
      api.get<TransactionOut>(`/transactions/${trxId}`, { signal }).then((r) => r.data),
  });

  const voidMut = useMutation({
    mutationFn: () => api.post(`/transactions/${trxId}/void`, { reason: reason.trim() }),
    onSuccess: () => {
      void message.success(t.trx.voidDone);
      setVoidOpen(false);
      setReason("");
      // Badge + grids must follow the reversed stock (T-711).
      queryClient.invalidateQueries();
    },
  });

  if (isPending || !trx) {
    return (
      <div style={{ display: "flex", justifyContent: "center", padding: 48 }}>
        <Card loading />
      </div>
    );
  }

  const voided = trx.status === "voided";

  return (
    <>
      <PageHeader
        title={trx.transaction_no}
        subtitle={t.trx.detailTitle}
        actions={
          can("transaction:void") && !voided ? (
            <Button danger onClick={() => setVoidOpen(true)}>
              {t.trx.voidAction}
            </Button>
          ) : undefined
        }
      />

      <Card style={{ marginBottom: 16 }}>
        <Descriptions
          size="small"
          column={{ xs: 1, sm: 2, md: 3 }}
          items={[
            {
              key: "type",
              label: t.trx.filterType,
              children: (
                <Tag color={trx.type === "IN" ? "green" : "orange"}>
                  {trx.type === "IN" ? t.trx.typeIn : t.trx.typeOut}
                </Tag>
              ),
            },
            {
              key: "status",
              label: t.common.status,
              children: voided ? (
                <Tag color="red">{t.trx.statusVoided}</Tag>
              ) : (
                <Tag color="blue">{t.trx.statusPosted}</Tag>
              ),
            },
            { key: "date", label: t.trx.docDate, children: trx.transaction_date },
            { key: "wh", label: t.common.warehouse, children: trx.warehouse_name },
            { key: "ref", label: t.trx.referenceNo, children: trx.reference_no ?? "—" },
            { key: "cp", label: t.trx.createdBy, children: trx.counterparty ?? "—" },
            { key: "notes", label: t.trx.notes, span: 3, children: trx.notes ?? "—" },
            ...(voided
              ? [
                  {
                    key: "voided-at",
                    label: t.trx.voidedAt,
                    children: trx.voided_at ? new Date(trx.voided_at).toLocaleString("id-ID") : "—",
                  },
                  {
                    key: "void-reason",
                    label: t.trx.voidReasonLabel,
                    span: 2,
                    children: trx.void_reason ?? "—",
                  },
                ]
              : []),
          ]}
        />
      </Card>

      <Card title={`${t.trx.lines} (${trx.lines?.length ?? 0})`}>
        <Table<LineOut>
          rowKey={(r) => String(r.line_no)}
          columns={lineColumns}
          dataSource={trx.lines ?? []}
          pagination={false}
          size="small"
          scroll={{ x: "max-content" }}
        />
      </Card>

      <p>
        <Link to="/transactions">{t.trx.backToList}</Link>
      </p>

      <ConfirmModal
        open={voidOpen}
        title={t.trx.voidTitle}
        danger
        okText={t.trx.voidAction}
        loading={voidMut.isPending}
        disabledOk={reason.trim().length < 3}
        onOk={() => voidMut.mutate()}
        onCancel={() => setVoidOpen(false)}
      >
        <p style={{ marginTop: 0 }}>{t.trx.voidConfirmText}</p>
        <label className="rhf-field">
          <span className="rhf-field__label">{t.trx.voidReason}</span>
          <Input.TextArea
            rows={3}
            maxLength={2000}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        </label>
      </ConfirmModal>
    </>
  );
}
