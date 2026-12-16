/**
 * Navigation model (T-606): one source of truth for sidebar entries and
 * route guards. `perm` gates visibility only; routes wrap themselves in
 * RequirePermission with the same code.
 */
/* eslint-disable react-refresh/only-export-components -- pure data for the
   sidebar; there are no component exports in this file. */
import type { ReactNode } from "react";
import {
  AlertOutlined,
  AuditOutlined,
  BarChartOutlined,
  BoxPlotOutlined,
  ClusterOutlined,
  HistoryOutlined,
  ImportOutlined,
  LogoutOutlined,
  ProfileOutlined,
  SafetyCertificateOutlined,
  ShopOutlined,
  TeamOutlined,
} from "@ant-design/icons";

export interface NavEntry {
  key: string; // route path
  labelKey: keyof typeof import("../lib/locale").t.nav;
  perm: string | null; // null = always visible when authenticated
  group: "operational" | "master" | "admin";
  icon: ReactNode;
}

export const NAV_ENTRIES: NavEntry[] = [
  {
    key: "/",
    labelKey: "dashboard",
    perm: "dashboard:view",
    group: "operational",
    icon: <BarChartOutlined />,
  },
  {
    key: "/stock-in/new",
    labelKey: "stockIn",
    perm: "stock_in:create",
    group: "operational",
    icon: <ImportOutlined />,
  },
  {
    key: "/stock-out/new",
    labelKey: "stockOut",
    perm: "stock_out:create",
    group: "operational",
    icon: <LogoutOutlined />,
  },
  {
    key: "/transactions",
    labelKey: "transactions",
    perm: "transaction:view",
    group: "operational",
    icon: <HistoryOutlined />,
  },
  {
    key: "/stock",
    labelKey: "stock",
    perm: "stock:view",
    group: "operational",
    icon: <ShopOutlined />,
  },
  {
    key: "/alerts/low-stock",
    labelKey: "lowStock",
    perm: "stock:view",
    group: "operational",
    icon: <AlertOutlined />,
  },
  {
    key: "/items",
    labelKey: "items",
    perm: "item:view",
    group: "master",
    icon: <ProfileOutlined />,
  },
  {
    key: "/categories",
    labelKey: "categories",
    perm: "category:view",
    group: "master",
    icon: <ClusterOutlined />,
  },
  {
    key: "/warehouses",
    labelKey: "warehouses",
    perm: "warehouse:view",
    group: "master",
    icon: <BoxPlotOutlined />,
  },
  {
    key: "/users",
    labelKey: "users",
    perm: "user:manage",
    group: "admin",
    icon: <TeamOutlined />,
  },
  {
    key: "/roles",
    labelKey: "roles",
    perm: "role:manage",
    group: "admin",
    icon: <SafetyCertificateOutlined />,
  },
  {
    key: "/audit",
    labelKey: "audit",
    perm: "audit:view",
    group: "admin",
    icon: <AuditOutlined />,
  },
];

export const NAV_GROUPS = {
  operational: { labelKey: "sectionOperational", order: 1 },
  master: { labelKey: "sectionMaster", order: 2 },
  admin: { labelKey: "sectionAdmin", order: 3 },
} as const;
