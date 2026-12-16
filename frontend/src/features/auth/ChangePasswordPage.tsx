/**
 * Change-password page (T-604). Doubles as the forced-change screen when
 * `must_change_password` is set (the RequirePasswordChange guard parks the
 * user here); in that mode there is no way out until it succeeds.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { Alert, App, Button, Card, Typography } from "antd";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { z } from "zod";
import { toApiError } from "../../api/client";
import { RhfTextField } from "../../components/RhfField";
import { t } from "../../lib/locale";
import { useAuth } from "./authContext";

const schema = z
  .object({
    current_password: z.string().min(1, { message: t.auth.currentPassword }),
    new_password: z.string().min(10, { message: t.auth.passwordRule }),
    confirm: z.string().min(1, { message: t.auth.confirmPassword }),
  })
  .refine((v) => v.new_password === v.confirm, {
    path: ["confirm"],
    message: t.auth.passwordMismatch,
  });
type FormValues = z.infer<typeof schema>;

export default function ChangePasswordPage() {
  const { user, changePassword } = useAuth();
  const navigate = useNavigate();
  const { message } = App.useApp();
  const forced = user?.must_change_password === true;
  const { control, handleSubmit, setError, formState } = useForm<FormValues>({
    resolver: zodResolver(schema),
  });

  const onSubmit = handleSubmit(async (values) => {
    try {
      await changePassword(values.current_password, values.new_password);
      message.success(t.auth.changePasswordDone);
      navigate("/", { replace: true });
    } catch (err) {
      const e = toApiError(err);
      for (const [field, m] of Object.entries(e.fieldErrors)) {
        const key = field.replace(/^body\./, "") as keyof FormValues;
        if (key === "current_password" || key === "new_password") {
          setError(key, { message: m });
        }
      }
      if (Object.keys(e.fieldErrors).length === 0) {
        setError("new_password", { message: e.message });
      }
    }
  });

  return (
    <div className="auth-center">
      <Card
        title={<Typography.Text strong>{t.auth.changePasswordTitle}</Typography.Text>}
        style={{ width: 420 }}
      >
        {forced && (
          <Alert
            type="warning"
            showIcon
            message={t.auth.forcedChangeNotice}
            style={{ marginBottom: 16 }}
          />
        )}
        <form onSubmit={onSubmit} noValidate>
          <RhfTextField
            control={control}
            name="current_password"
            label={t.auth.currentPassword}
            autoComplete="current-password"
            autoFocus
            password
            error={formState.errors.current_password?.message ?? undefined}
          />
          <RhfTextField
            control={control}
            name="new_password"
            label={t.auth.newPassword}
            autoComplete="new-password"
            password
            helpOverride={t.auth.passwordRule}
            error={formState.errors.new_password?.message ?? undefined}
          />
          <RhfTextField
            control={control}
            name="confirm"
            label={t.auth.confirmPassword}
            autoComplete="new-password"
            password
            error={formState.errors.confirm?.message ?? undefined}
          />
          <Button
            type="primary"
            htmlType="submit"
            block
            loading={formState.isSubmitting}
          >
            {t.auth.changePassword}
          </Button>
        </form>
      </Card>
    </div>
  );
}
