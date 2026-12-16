/**
 * Application root: provider stack + router (Phase 6 wires the shell;
 * Phase 7 replaces the placeholder screens with real modules).
 */
import { QueryClientProvider } from "@tanstack/react-query";
import { App as AntApp, ConfigProvider } from "antd";
import idID from "antd/locale/id_ID";
import { useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { PlaceholderPage } from "./components/PageHeader";
import AppLayout from "./app/AppLayout";
import { ErrorBoundary } from "./app/ErrorBoundary";
import { RequireAuth, RequirePasswordChange, RequirePermission } from "./app/guards";
import { makeQueryClient } from "./app/queryClient";
import { NotifyBridge } from "./app/NotifyBridge";
import { NotFoundPage } from "./app/pages/StatusPages";
import { AuthProvider } from "./features/auth/AuthProvider";
import { useAuth } from "./features/auth/authContext";
import ChangePasswordPage from "./features/auth/ChangePasswordPage";
import LoginPage from "./features/auth/LoginPage";
import { t } from "./lib/locale";

function LoginPageRoute() {
  const { status } = useAuth();
  if (status === "authed") return <Navigate to="/" replace />;
  return <LoginPage />;
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPageRoute />} />
      <Route element={<RequireAuth />}>
        <Route path="/change-password" element={<ChangePasswordPage />} />
        <Route element={<RequirePasswordChange />}>
          <Route element={<AppLayout />}>
            <Route element={<RequirePermission code="dashboard:view" />}>
              <Route index element={<PlaceholderPage title={t.nav.dashboard} />} />
            </Route>
            <Route element={<RequirePermission code="item:view" />}>
              <Route path="items" element={<PlaceholderPage title={t.nav.items} />} />
            </Route>
            <Route element={<RequirePermission code="category:view" />}>
              <Route
                path="categories"
                element={<PlaceholderPage title={t.nav.categories} />}
              />
            </Route>
            <Route element={<RequirePermission code="warehouse:view" />}>
              <Route
                path="warehouses"
                element={<PlaceholderPage title={t.nav.warehouses} />}
              />
            </Route>
            <Route element={<RequirePermission code="stock:view" />}>
              <Route path="stock" element={<PlaceholderPage title={t.nav.stock} />} />
              <Route
                path="alerts/low-stock"
                element={<PlaceholderPage title={t.nav.lowStock} />}
              />
            </Route>
            <Route element={<RequirePermission code="stock_in:create" />}>
              <Route
                path="stock-in/new"
                element={<PlaceholderPage title={t.nav.stockIn} />}
              />
            </Route>
            <Route element={<RequirePermission code="stock_out:create" />}>
              <Route
                path="stock-out/new"
                element={<PlaceholderPage title={t.nav.stockOut} />}
              />
            </Route>
            <Route element={<RequirePermission code="transaction:view" />}>
              <Route
                path="transactions"
                element={<PlaceholderPage title={t.nav.transactions} />}
              />
            </Route>
            <Route path="profile" element={<PlaceholderPage title={t.nav.profile} />} />
            <Route element={<RequirePermission code="user:manage" />}>
              <Route path="users" element={<PlaceholderPage title={t.nav.users} />} />
            </Route>
            <Route element={<RequirePermission code="role:manage" />}>
              <Route path="roles" element={<PlaceholderPage title={t.nav.roles} />} />
            </Route>
            <Route element={<RequirePermission code="audit:view" />}>
              <Route path="audit" element={<PlaceholderPage title={t.nav.audit} />} />
            </Route>
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Route>
      </Route>
    </Routes>
  );
}

export default function App() {
  const [queryClient] = useState(makeQueryClient);
  return (
    <ConfigProvider locale={idID} theme={{ token: { borderRadius: 8 } }}>
      <AntApp>
        <ErrorBoundary>
          <NotifyBridge />
          <QueryClientProvider client={queryClient}>
            <AuthProvider>
              <BrowserRouter>
                <AppRoutes />
              </BrowserRouter>
            </AuthProvider>
          </QueryClientProvider>
        </ErrorBoundary>
      </AntApp>
    </ConfigProvider>
  );
}
