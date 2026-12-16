/**
 * react-hook-form ↔ antd bridges. antd v6 removed the Controller export,
 * so text fields are wired through useController with explicit value /
 * onChange / onBlur — controlled and version-proof. Layout is plain CSS
 * (no Form.Item) so it works independent of antd Form context quirks.
 */
import { Input } from "antd";
import type { Control, FieldPath } from "react-hook-form";
import { useController } from "react-hook-form";

export interface RhfTextFieldProps<T extends object> {
  control: Control<T>;
  name: FieldPath<T>;
  label: string;
  autoComplete?: string;
  password?: boolean;
  autoFocus?: boolean;
  /** Static helper text shown when there is no error. */
  helpOverride?: string;
  /** Server-side error for this field, if any. */
  error?: string | undefined;
}

export function RhfTextField<T extends object>({
  control,
  name,
  label,
  autoComplete,
  password,
  autoFocus,
  helpOverride,
  error,
}: RhfTextFieldProps<T>) {
  const { field, fieldState } = useController({ control, name });
  const invalid = Boolean(fieldState.error || error);
  const message = fieldState.error?.message ?? error ?? helpOverride;
  const Comp = password ? Input.Password : Input;
  return (
    <label className="rhf-field">
      <span className="rhf-field__label">{label}</span>
      <Comp
        autoComplete={autoComplete}
        autoFocus={autoFocus}
        status={invalid ? "error" : undefined}
        value={field.value}
        onChange={field.onChange}
        onBlur={field.onBlur}
      />
      {message && (
        <span
          className={invalid ? "rhf-field__error" : "rhf-field__help"}
        >
          {message}
        </span>
      )}
    </label>
  );
}
