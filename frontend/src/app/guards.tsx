/**
 * Route guards (T-605): authentication, permission, and the forced
 * password-change gate. Permission checks only shape the UI — the backend
 * remains the authority on every request.
 */
import { Spin } from "antd";
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { t } from "../lib/locale";
import { useAuth } from "../features/auth/authContext";
import { ForbiddenPage } from "./pages/StatusPages";

export function FullPageSpin({ label = t.common.loading }: { label?: string }) {
  return (
    <div
      style={{
        minHeight: "60vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <Spin size="large" description={label}>
        <div style={{ padding: 40 }} />
      </Spin>
    </div>
  );
}

/** Requires a live session; bounces to /login remembering the target. */
export function RequireAuth() {
  const { status } = useAuth();
  const location = useLocation();
  if (status === "loading") return <FullPageSpin />;
  if (status === "anon")
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: location.pathname + location.search }}
      />
    );
  return <Outlet />;
}

/** While must_change_password is set, every guarded route redirects. */
export function RequirePasswordChange() {
  const { user } = useAuth();
  if (user?.must_change_password) return <Navigate to="/change-password" replace />;
  return <Outlet />;
}

/** Renders the 403 page when the session lacks the permission. */
export function RequirePermission({ code }: { code: string }) {
  const { can } = useAuth();
  if (!can(code)) return <ForbiddenPage />;
  return <Outlet />;
}
