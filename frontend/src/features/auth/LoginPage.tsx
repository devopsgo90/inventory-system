/** Login page (T-604). On success routes to the originally requested page. */
import { zodResolver } from "@hookform/resolvers/zod";
import { Alert, Button, Card, Typography } from "antd";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useLocation, useNavigate } from "react-router-dom";
import { z } from "zod";
import { toApiError } from "../../api/client";
import { RhfTextField } from "../../components/RhfField";
import { APP_NAME } from "../../lib/constants";
import { t } from "../../lib/locale";
import { useAuth } from "./authContext";

const schema = z.object({
  username: z.string().min(1, { message: t.auth.username }),
  password: z.string().min(1, { message: t.auth.password }),
});
type FormValues = z.infer<typeof schema>;

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [serverError, setServerError] = useState<string | null>(null);
  const { control, handleSubmit, setError, formState } = useForm<FormValues>({
    resolver: zodResolver(schema),
  });

  const onSubmit = handleSubmit(async (values) => {
    setServerError(null);
    try {
      const user = await login(values.username, values.password);
      if (user.must_change_password) {
        navigate("/change-password", { replace: true });
        return;
      }
      const from = (location.state as { from?: string } | null)?.from;
      navigate(from ?? "/", { replace: true });
    } catch (err) {
      const e = toApiError(err);
      setServerError(e.message);
      for (const [field, message] of Object.entries(e.fieldErrors)) {
        if (field === "username" || field === "password") {
          setError(field, { message });
        }
      }
    }
  });

  return (
    <div className="auth-center">
      <Card
        title={
          <Typography.Text strong>
            {APP_NAME} — {t.auth.loginTitle}
          </Typography.Text>
        }
        style={{ width: 380 }}
      >
        <form onSubmit={onSubmit} noValidate>
          {serverError && (
            <Alert
              type="error"
              showIcon
              message={serverError}
              style={{ marginBottom: 16 }}
            />
          )}
          <RhfTextField
            control={control}
            name="username"
            label={t.auth.username}
            autoComplete="username"
            autoFocus
            error={formState.errors.username?.message ?? undefined}
          />
          <RhfTextField
            control={control}
            name="password"
            label={t.auth.password}
            autoComplete="current-password"
            password
            error={formState.errors.password?.message ?? undefined}
          />
          <Button
            type="primary"
            htmlType="submit"
            block
            loading={formState.isSubmitting}
          >
            {t.auth.login}
          </Button>
        </form>
      </Card>
    </div>
  );
}
