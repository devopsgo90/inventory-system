/**
 * Profile screen (T-716): own details and the change-password form
 * (reuses AuthProvider.changePassword, which revokes other sessions).
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { App, Button, Card, Descriptions, Flex, Tag } from "antd";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PageHeader } from "../../components/PageHeader";
import { RhfTextField } from "../../components/RhfField";
import { useAuth } from "../auth/authContext";
import { t } from "../../lib/locale";

const pwSchema = z
  .object({
    current: z.string().min(1, { message: t.validation.required }),
    next: z.string().min(10, { message: t.auth.passwordRule }),
    confirm: z.string(),
  })
  .refine((v) => v.next === v.confirm, {
    message: t.auth.passwordMismatch,
    path: ["confirm"],
  });

type PwForm = z.infer<typeof pwSchema>;

export default function ProfilePage() {
  const { user, changePassword } = useAuth();
  const { message } = App.useApp();
  const { control, handleSubmit, reset, setError } = useForm<PwForm>({
    resolver: zodResolver(pwSchema),
    defaultValues: { current: "", next: "", confirm: "" },
  });

  async function onSubmit(v: PwForm) {
    try {
      await changePassword(v.current, v.next);
      void message.success(t.auth.changePasswordDone);
      reset();
    } catch (err: unknown) {
      const e = err as { code?: string; fieldErrors?: Record<string, string>; message?: string };
      if (e?.fieldErrors?.current_password) {
        setError("current", { message: e.fieldErrors.current_password });
      } else if (e?.fieldErrors?.new_password) {
        setError("next", { message: e.fieldErrors.new_password });
      } else {
        void message.error(e?.message ?? t.errors.saveFailed);
      }
    }
  }

  return (
    <>
      <PageHeader title={t.profile.title} />
      <Flex vertical gap={16} style={{ maxWidth: 860 }}>
        <Card size="small">
          <Descriptions
            size="small"
            column={{ xs: 1, sm: 2 }}
            items={[
              { key: "uname", label: t.auth.username, children: user?.username ?? "—" },
              { key: "name", label: t.user.fullName, children: user?.full_name ?? "—" },
              { key: "email", label: t.user.email, children: user?.email ?? "—" },
              { key: "role", label: t.profile.roleLabel, children: user?.role.name ?? "—" },
            ]}
          />
        </Card>

        <Card size="small" title={t.profile.permissionList}>
          <Flex gap={4} wrap>
            {(user?.permissions ?? []).map((p) => (
              <Tag key={p}>{p}</Tag>
            ))}
          </Flex>
        </Card>

        <Card size="small" title={t.profile.changePasswordBox}>
          <form
            onSubmit={handleSubmit((v) => void onSubmit(v))}
            style={{ display: "grid", gap: 12, maxWidth: 420 }}
          >
            <RhfTextField
              control={control}
              name="current"
              label={t.auth.currentPassword}
              password
              autoComplete="current-password"
            />
            <RhfTextField
              control={control}
              name="next"
              label={t.auth.newPassword}
              password
              autoComplete="new-password"
              helpOverride={t.auth.passwordRule}
            />
            <RhfTextField
              control={control}
              name="confirm"
              label={t.auth.confirmPassword}
              password
              autoComplete="new-password"
            />
            <Button type="primary" htmlType="submit">
              {t.auth.changePassword}
            </Button>
          </form>
        </Card>
      </Flex>
    </>
  );
}
