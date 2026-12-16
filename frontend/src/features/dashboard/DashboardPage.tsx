/**
 * Dashboard (T-712): summary cards, 30-day movement chart, latest
 * transactions, top-10 low stock and stock distribution — all fed by the
 * Phase-5 /dashboard endpoints (FR-DASH-01..05).
 */
import { useQuery } from "@tanstack/react-query";
import { Card, Col, Row, Statistic, Table, Tag, Typography } from "antd";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import type {
  DashboardSummary,
  LowStockRow,
  MovementsOut,
  PagedList,
  RecentTransactionsOut,
  StockDistributionOut,
} from "../../api/types";
import { DistributionBars, MovementsChart } from "../../components/charts";
import { PageHeader } from "../../components/PageHeader";
import { t } from "../../lib/locale";

export default function DashboardPage() {
  const { data: summary } = useQuery({
    queryKey: ["dashboard", "summary"],
    queryFn: ({ signal }) =>
      api.get<DashboardSummary>("/dashboard/summary", { signal }).then((r) => r.data),
  });

  const { data: movements } = useQuery({
    queryKey: ["dashboard", "movements", 30],
    queryFn: ({ signal }) =>
      api
        .get<MovementsOut>("/dashboard/movements", { params: { days: 30 }, signal })
        .then((r) => r.data),
  });

  const { data: recent } = useQuery({
    queryKey: ["dashboard", "recent"],
    queryFn: ({ signal }) =>
      api
        .get<RecentTransactionsOut>("/dashboard/recent-transactions", { signal })
        .then((r) => r.data),
  });

  const { data: distribution } = useQuery({
    queryKey: ["dashboard", "distribution"],
    queryFn: ({ signal }) =>
      api
        .get<StockDistributionOut>("/dashboard/stock-distribution", { signal })
        .then((r) => r.data),
  });

  const { data: lowStock } = useQuery({
    queryKey: ["dashboard", "top-low"],
    queryFn: ({ signal }) =>
      api
        .get<PagedList<LowStockRow>>("/stock/low", {
          params: { page_size: 10, sort: "-shortage" },
          signal,
        })
        .then((r) => r.data),
  });

  return (
    <>
      <PageHeader title={t.dashboard.title} />

      <Row gutter={[16, 16]}>
        <Col xs={12} md={8} lg={4}>
          <Card size="small">
            <Statistic title={t.dashboard.activeItems} value={summary?.active_items ?? 0} />
          </Card>
        </Col>
        <Col xs={12} md={8} lg={4}>
          <Card size="small">
            <Statistic title={t.dashboard.warehouses} value={summary?.warehouses ?? 0} />
          </Card>
        </Col>
        <Col xs={12} md={8} lg={4}>
          <Card size="small">
            <Statistic
              title={t.dashboard.lowItems}
              value={summary?.low_stock_items ?? 0}
              valueStyle={{ color: "#fa8c16" }}
            />
          </Card>
        </Col>
        <Col xs={12} md={8} lg={4}>
          <Card size="small">
            <Statistic
              title={t.dashboard.outItems}
              value={summary?.out_of_stock_items ?? 0}
              valueStyle={{ color: "#d4380d" }}
            />
          </Card>
        </Col>
        <Col xs={12} md={8} lg={4}>
          <Card size="small">
            <Statistic title={t.dashboard.trxTodayIn} value={summary?.transactions_today_in ?? 0} />
          </Card>
        </Col>
        <Col xs={12} md={8} lg={4}>
          <Card size="small">
            <Statistic
              title={t.dashboard.trxTodayOut}
              value={summary?.transactions_today_out ?? 0}
            />
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={14}>
          <Card size="small" title={t.dashboard.movements30d}>
            {movements ? <MovementsChart points={movements.points} /> : <Card loading />}
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card
            size="small"
            title={t.dashboard.recent}
            extra={<Link to="/transactions">{t.nav.transactions}</Link>}
          >
            <Table
              size="small"
              rowKey="id"
              pagination={false}
              dataSource={recent?.items ?? []}
              locale={{ emptyText: t.dashboard.emptyRecent }}
              columns={[
                {
                  title: "No.",
                  dataIndex: "transaction_no",
                  render: (v: string, r) => (
                    <Link to={`/transactions/${r.id}`}>{v}</Link>
                  ),
                },
                {
                  title: t.trx.filterType,
                  dataIndex: "type",
                  width: 80,
                  render: (v: string) => (
                    <Tag color={v === "IN" ? "green" : "orange"}>
                      {v === "IN" ? t.trx.typeIn : t.trx.typeOut}
                    </Tag>
                  ),
                },
                { title: t.trx.docDate, dataIndex: "transaction_date", width: 100 },
                {
                  title: t.common.quantity,
                  dataIndex: "total_quantity",
                  width: 90,
                  align: "right",
                },
              ]}
            />
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={8}>
          <Card
            size="small"
            title={t.dashboard.topLow}
            extra={<Link to="/alerts/low-stock">{t.nav.lowStock}</Link>}
          >
            <Table<LowStockRow>
              size="small"
              rowKey="item_id"
              pagination={false}
              dataSource={lowStock?.items ?? []}
              columns={[
                {
                  title: t.common.item,
                  dataIndex: "item_name",
                  ellipsis: true,
                  render: (v: string, r) => <Link to={`/items/${r.item_id}`}>{v}</Link>,
                },
                { title: t.item.totalStock, dataIndex: "total_stock", width: 80, align: "right" },
                {
                  title: t.stock.shortage,
                  dataIndex: "shortage",
                  width: 80,
                  align: "right",
                  render: (v: string) => (
                    <Typography.Text type="danger">{v}</Typography.Text>
                  ),
                },
              ]}
            />
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card size="small" title={`${t.dashboard.distribution} — ${t.dashboard.byWarehouse}`}>
            {distribution ? (
              <DistributionBars
                rows={distribution.by_warehouse.map((d) => ({
                  name: d.name,
                  value: Number(d.total_quantity),
                }))}
              />
            ) : (
              <Card loading />
            )}
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card size="small" title={`${t.dashboard.distribution} — ${t.dashboard.byCategory}`}>
            {distribution ? (
              <DistributionBars
                rows={distribution.by_category.map((d) => ({
                  name: d.name,
                  value: Number(d.total_quantity),
                }))}
              />
            ) : (
              <Card loading />
            )}
          </Card>
        </Col>
      </Row>
    </>
  );
}
