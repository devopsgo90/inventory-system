/**
 * Transaction history (T-708): server-paged list with type / warehouse /
 * status / date-range / search filters synced to the URL and a
 * range-guarded Excel export (FR-HIST-01, FR-EXP-03).
 */
import { useQuery } from "@tanstack/react-query";
import { DatePicker, Flex, Input, Select, Tag, Typography } from "antd";
import dayjs from "dayjs";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import type { PagedList, TransactionOut, WarehouseOut } from "../../api/types";
import { DataTable, type DataTableColumns } from "../../components/DataTable";
import { ExportButton } from "../../components/ExportButton";
import { PageHeader } from "../../components/PageHeader";
import { useAuth } from "../auth/authContext";
import { t } from "../../lib/locale";
import { useUrlParam } from "../../lib/urlState";

const { RangePicker } = DatePicker;

export default function TransactionsPage() {
  const { can } = useAuth();
  const [search, setSearch] = useUrlParam("search");
  const [type, setType] = useUrlParam("type");
  const [status, setStatus] = useUrlParam("status");
  const [warehouseId, setWarehouseId] = useUrlParam("warehouse_id");
  const [dateFrom, setDateFrom] = useUrlParam("date_from");
  const [dateTo, setDateTo] = useUrlParam("date_to");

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

  const hasRange = dateFrom !== "" && dateTo !== "";

  const columns: DataTableColumns<TransactionOut> = [
    {
      title: "No.",
      dataIndex: "transaction_no",
      sorter: true,
      width: 170,
      render: (v: string, row) => <Link to={`/transactions/${row.id}`}>{v}</Link>,
    },
    {
      title: t.trx.filterType,
      dataIndex: "type",
      width: 100,
      render: (v: string) => (
        <Tag color={v === "IN" ? "green" : "orange"}>
          {v === "IN" ? t.trx.typeIn : t.trx.typeOut}
        </Tag>
      ),
    },
    {
      title: t.common.status,
      dataIndex: "status",
      width: 120,
      render: (v: string) =>
        v === "voided" ? (
          <Tag color="red">{t.trx.statusVoided}</Tag>
        ) : (
          <Tag color="blue">{t.trx.statusPosted}</Tag>
        ),
    },
    { title: t.trx.docDate, dataIndex: "transaction_date", width: 120, sorter: true },
    { title: t.common.warehouse, dataIndex: "warehouse_name", responsive: ["md"] },
    { title: t.trx.referenceNo, dataIndex: "reference_no", responsive: ["lg"] },
    { title: t.trx.createdBy, dataIndex: "counterparty", responsive: ["xl"] },
  ];

  return (
    <>
      <PageHeader
        title={t.trx.historyTitle}
        actions={
          can("report:export") ? (
            <Typography.Text>
              <ExportButton
                path="/exports/transactions"
                params={{
                  date_from: dateFrom,
                  date_to: dateTo,
                  type: type || undefined,
                  status: status || undefined,
                  warehouse_id: warehouseId || undefined,
                  search: search || undefined,
                }}
                filename={`transaksi-${dateFrom}-sd-${dateTo}.xlsx`}
                disabled={!hasRange}
              >
                {hasRange ? t.export.button : t.export.needDateRange}
              </ExportButton>
            </Typography.Text>
          ) : undefined
        }
      />
      <DataTable<TransactionOut>
        endpoint="/transactions"
        columns={columns}
        rowKey={(r) => String(r.id)}
        params={{
          search: search || undefined,
          type: type || undefined,
          status: status || undefined,
          warehouse_id: warehouseId || undefined,
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
        }}
        toolbar={
          <Flex gap={8} style={{ marginBottom: 12 }} wrap>
            <Input.Search
              allowClear
              placeholder={`${t.trx.referenceNo} / No.`}
              defaultValue={search}
              onSearch={(v) => setSearch(v.trim())}
              style={{ width: 220 }}
            />
            <Select
              allowClear
              placeholder={t.trx.filterType}
              value={type || undefined}
              onChange={(v) => setType(v ?? "")}
              style={{ width: 120 }}
              options={[
                { value: "IN", label: t.trx.typeIn },
                { value: "OUT", label: t.trx.typeOut },
              ]}
            />
            <Select
              allowClear
              placeholder={t.trx.filterStatus}
              value={status || undefined}
              onChange={(v) => setStatus(v ?? "")}
              style={{ width: 130 }}
              options={[
                { value: "posted", label: t.trx.statusPosted },
                { value: "voided", label: t.trx.statusVoided },
              ]}
            />
            <Select
              allowClear
              placeholder={t.stock.filterWarehouse}
              value={warehouseId || undefined}
              onChange={(v) => setWarehouseId(v ?? "")}
              style={{ width: 180 }}
              options={(warehouses ?? []).map((w) => ({ value: String(w.id), label: w.name }))}
            />
            <RangePicker
              value={
                hasRange ? [dayjs(dateFrom, "YYYY-MM-DD"), dayjs(dateTo, "YYYY-MM-DD")] : null
              }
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
