/**
 * App layout (T-606): collapsible sidebar filtered by permission, top bar
 * with the low-stock badge and the user menu, content outlet.
 */
import { AlertOutlined, MenuFoldOutlined, MenuUnfoldOutlined } from "@ant-design/icons";
import { useQuery } from "@tanstack/react-query";
import {
  Avatar,
  Badge,
  Button,
  Dropdown,
  Flex,
  Layout,
  Menu,
  Tooltip,
  Typography,
} from "antd";
import { useMemo, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type { LowStockCount } from "../api/types";
import { useAuth } from "../features/auth/authContext";
import { APP_NAME } from "../lib/constants";
import { t } from "../lib/locale";
import { NAV_ENTRIES, NAV_GROUPS, type NavEntry } from "./nav";

const { Header, Sider, Content } = Layout;

export function LowStockBadge() {
  const { can } = useAuth();
  const { data } = useQuery({
    queryKey: ["stock", "low-count"],
    queryFn: ({ signal }) =>
      api.get<LowStockCount>("/stock/low/count", { signal }).then((r) => r.data),
    enabled: can("stock:view"),
    refetchInterval: 60_000,
  });
  const count = (data?.low ?? 0) + (data?.out_of_stock ?? 0);
  return (
    <Link to="/alerts/low-stock" aria-label={t.alerts.lowStock}>
      <Tooltip title={t.alerts.lowStock}>
        <Badge count={count} size="small" offset={[2, -2]} overflowCount={99}>
          <AlertOutlined style={{ fontSize: 18, color: count ? "#d4380d" : "#8c8c8c" }} />
        </Badge>
      </Tooltip>
    </Link>
  );
}

function buildMenu(entries: NavEntry[]) {
  return (Object.keys(NAV_GROUPS) as (keyof typeof NAV_GROUPS)[])
    .sort((a, b) => NAV_GROUPS[a].order - NAV_GROUPS[b].order)
    .map((group) => {
      const children = entries
        .filter((e) => e.group === group)
        .map((e) => ({
          key: e.key,
          label: <Link to={e.key}>{t.nav[e.labelKey]}</Link>,
          icon: e.icon,
        }));
      if (children.length === 0) return null;
      return {
        key: `group:${group}`,
        label: t.nav[NAV_GROUPS[group].labelKey],
        type: "group" as const,
        children,
      };
    })
    .filter((x): x is NonNullable<typeof x> => x !== null);
}

export default function AppLayout() {
  const { user, can, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(false);

  const visibleEntries = useMemo(
    () => NAV_ENTRIES.filter((e) => e.perm === null || can(e.perm)),
    [can],
  );
  const menuItems = useMemo(() => buildMenu(visibleEntries), [visibleEntries]);
  const selected = useMemo(() => {
    const path = location.pathname;
    const exact = visibleEntries.find((e) => e.key === path);
    if (exact) return [exact.key];
    const prefix = [...visibleEntries]
      .filter((e) => e.key !== "/" && path.startsWith(e.key))
      .sort((a, b) => b.key.length - a.key.length)[0];
    return prefix ? [prefix.key] : [path];
  }, [location.pathname, visibleEntries]);

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Sider
        collapsible
        collapsed={collapsed}
        trigger={null}
        width={232}
        theme="light"
        style={{ borderInlineEnd: "1px solid #e5e7eb" }}
      >
        <Flex align="center" gap={8} style={{ padding: "14px 16px", fontWeight: 600 }}>
          <span style={{ fontSize: 18, whiteSpace: "nowrap" }}>
            {collapsed ? t.app.shortName : APP_NAME}
          </span>
        </Flex>
        <Menu
          mode="inline"
          items={menuItems}
          selectedKeys={selected}
          style={{ borderInlineEnd: "none" }}
        />
      </Sider>
      <Layout>
        <Header
          style={{
            background: "#fff",
            padding: "0 16px",
            borderBottom: "1px solid #e5e7eb",
            display: "flex",
            alignItems: "center",
            gap: 16,
            position: "sticky",
            top: 0,
            zIndex: 10,
          }}
        >
          <Button
            type="text"
            aria-label="Menu"
            icon={collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
            onClick={() => setCollapsed((v) => !v)}
          />
          <div style={{ flex: 1 }} />
          <LowStockBadge />
          <Dropdown
            menu={{
              items: [
                {
                  key: "profile",
                  label: t.nav.profile,
                  onClick: () => navigate("/profile"),
                },
                {
                  key: "change-password",
                  label: t.auth.changePassword,
                  onClick: () => navigate("/change-password"),
                },
                { type: "divider" },
                {
                  key: "logout",
                  label: t.auth.logout,
                  danger: true,
                  onClick: () =>
                    void logout().then(() => navigate("/login", { replace: true })),
                },
              ],
            }}
          >
            <Flex align="center" gap={8} style={{ cursor: "pointer" }}>
              <Avatar size="small" style={{ background: "#1677ff" }}>
                {user?.full_name?.slice(0, 1)?.toUpperCase() ?? "?"}
              </Avatar>
              <Typography.Text>{user?.full_name}</Typography.Text>
            </Flex>
          </Dropdown>
        </Header>
        <Content style={{ padding: 24 }}>
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  );
}
