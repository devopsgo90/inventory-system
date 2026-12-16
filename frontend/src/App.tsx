/**
 * Application root: provider stack + router (Phase 6 wires the shell;
 * Phase 7 replaces the placeholder screens with real modules).
 */
import { QueryClientProvider } from "@tanstack/react-query";
import { App as AntApp, ConfigProvider } from "antd";
import idID from "antd/locale/id_ID";
import { useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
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
import AuditPage from "./features/audit/AuditPage";
import CategoriesPage from "./features/categories/CategoriesPage";
import DashboardPage from "./features/dashboard/DashboardPage";
import ItemDetailPage from "./features/items/ItemDetailPage";
import ItemFormPage from "./features/items/ItemFormPage";
import ItemsPage from "./features/items/ItemsPage";
import ProfilePage from "./features/profile/ProfilePage";
import RolesPage from "./features/roles/RolesPage";
import { CurrentStockPage, LowStockPage } from "./features/stock/StockPages";
import StockFormPage from "./features/transactions/StockFormPage";
import TransactionDetailPage from "./features/transactions/TransactionDetailPage";
import TransactionsPage from "./features/transactions/TransactionsPage";
import UsersPage from "./features/users/UsersPage";
import WarehousesPage, { WarehouseDetailPage } from "./features/warehouses/WarehousesPage";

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
              <Route index element={<DashboardPage />} />
            </Route>
            <Route element={<RequirePermission code="item:view" />}>
              <Route path="items" element={<ItemsPage />} />
              <Route path="items/:id" element={<ItemDetailPage />} />
            </Route>
            <Route element={<RequirePermission code="item:manage" />}>
              <Route path="items/new" element={<ItemFormPage />} />
              <Route path="items/:id/edit" element={<ItemFormPage />} />
            </Route>
            <Route element={<RequirePermission code="category:view" />}>
              <Route path="categories" element={<CategoriesPage />} />
            </Route>
            <Route element={<RequirePermission code="warehouse:view" />}>
              <Route path="warehouses" element={<WarehousesPage />} />
              <Route path="warehouses/:id" element={<WarehouseDetailPage />} />
            </Route>
            <Route element={<RequirePermission code="stock:view" />}>
              <Route path="stock" element={<CurrentStockPage />} />
              <Route path="alerts/low-stock" element={<LowStockPage />} />
            </Route>
            <Route element={<RequirePermission code="stock_in:create" />}>
              <Route path="stock-in/new" element={<StockFormPage kind="in" />} />
            </Route>
            <Route element={<RequirePermission code="stock_out:create" />}>
              <Route path="stock-out/new" element={<StockFormPage kind="out" />} />
            </Route>
            <Route element={<RequirePermission code="transaction:view" />}>
              <Route path="transactions" element={<TransactionsPage />} />
              <Route path="transactions/:id" element={<TransactionDetailPage />} />
            </Route>
            <Route path="profile" element={<ProfilePage />} />
            <Route element={<RequirePermission code="user:manage" />}>
              <Route path="users" element={<UsersPage />} />
            </Route>
            <Route element={<RequirePermission code="role:manage" />}>
              <Route path="roles" element={<RolesPage />} />
            </Route>
            <Route element={<RequirePermission code="audit:view" />}>
              <Route path="audit" element={<AuditPage />} />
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
