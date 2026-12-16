/**
 * react-hook-form ↔ antd bridges. antd v6 removed the Controller export,
 * so text fields are wired through useController with explicit value /
 * onChange / onBlur — controlled and version-proof. Layout is plain CSS
 * (no Form.Item) so it works independent of antd Form context quirks.
 */
import { Input, InputNumber, Select, Switch } from "antd";
import type { ReactNode } from "react";
import type { Control, FieldPath } from "react-hook-form";
import { useController } from "react-hook-form";

export interface RhfTextFieldProps<T extends object> {
  control: Control<T>;
  name: FieldPath<T>;
  label: string;
  autoComplete?: string;
  password?: boolean;
  autoFocus?: boolean;
  disabled?: boolean;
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
  disabled,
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
        disabled={disabled}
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

/* ------------------------------------------------------------------ */
/* Phase 7 additions: same controlled-bridge pattern for other inputs.  */
/* ------------------------------------------------------------------ */

interface FieldShellProps {
  label: string;
  invalid: boolean;
  message?: string;
  children: ReactNode;
}

function FieldShell({ label, invalid, message, children }: FieldShellProps) {
  return (
    <label className="rhf-field">
      <span className="rhf-field__label">{label}</span>
      {children}
      {message && (
        <span className={invalid ? "rhf-field__error" : "rhf-field__help"}>{message}</span>
      )}
    </label>
  );
}

export interface RhfSelectProps<T extends object, V> {
  control: Control<T>;
  name: FieldPath<T>;
  label: string;
  options: { value: V; label: string }[];
  placeholder?: string;
  disabled?: boolean;
  allowClear?: boolean;
  /** Static helper text shown when there is no error. */
  helpOverride?: string;
  error?: string;
}

export function RhfSelect<T extends object, V extends string | number>({
  control,
  name,
  label,
  options,
  placeholder,
  disabled,
  allowClear,
  helpOverride,
  error,
}: RhfSelectProps<T, V>) {
  const { field, fieldState } = useController({ control, name });
  const invalid = Boolean(fieldState.error || error);
  return (
    <FieldShell
      label={label}
      invalid={invalid}
      message={fieldState.error?.message ?? error ?? helpOverride}
    >
      <Select
        placeholder={placeholder}
        disabled={disabled}
        allowClear={allowClear}
        status={invalid ? "error" : undefined}
        value={(field.value as V | null) ?? undefined}
        onChange={(v) => field.onChange(v ?? null)}
        options={options}
        showSearch
        optionFilterProp="label"
      />
    </FieldShell>
  );
}

export interface RhfTextareaProps<T extends object> {
  control: Control<T>;
  name: FieldPath<T>;
  label: string;
  rows?: number;
  maxLength?: number;
  error?: string;
}

export function RhfTextarea<T extends object>({
  control,
  name,
  label,
  rows = 3,
  maxLength,
  error,
}: RhfTextareaProps<T>) {
  const { field, fieldState } = useController({ control, name });
  const invalid = Boolean(fieldState.error || error);
  const message = fieldState.error?.message ?? error;
  return (
    <FieldShell label={label} invalid={invalid} message={message}>
      <Input.TextArea
        rows={rows}
        maxLength={maxLength}
        status={invalid ? "error" : undefined}
        value={(field.value as string | null) ?? ""}
        onChange={(e) => field.onChange(e.target.value)}
        onBlur={field.onBlur}
      />
    </FieldShell>
  );
}

export interface RhfNumberProps<T extends object> {
  control: Control<T>;
  name: FieldPath<T>;
  label: string;
  min?: number;
  precision?: number;
  helpOverride?: string;
  error?: string;
}

export function RhfNumber<T extends object>({
  control,
  name,
  label,
  min = 0,
  precision = 0,
  helpOverride,
  error,
}: RhfNumberProps<T>) {
  const { field, fieldState } = useController({ control, name });
  const invalid = Boolean(fieldState.error || error);
  return (
    <FieldShell
      label={label}
      invalid={invalid}
      message={fieldState.error?.message ?? error ?? helpOverride}
    >
      <InputNumber
        style={{ width: "100%" }}
        min={min}
        precision={precision}
        status={invalid ? "error" : undefined}
        value={field.value as number | null}
        onChange={(v) => field.onChange(v)}
        onBlur={field.onBlur}
      />
    </FieldShell>
  );
}

export interface RhfSwitchProps<T extends object> {
  control: Control<T>;
  name: FieldPath<T>;
  label: string;
  disabled?: boolean;
}

export function RhfSwitch<T extends object>({
  control,
  name,
  label,
  disabled,
}: RhfSwitchProps<T>) {
  const { field } = useController({ control, name });
  return (
    <label className="rhf-field">
      <span className="rhf-field__label">{label}</span>
      <Switch
        checked={Boolean(field.value)}
        disabled={disabled}
        onChange={(checked) => field.onChange(checked)}
      />
    </label>
  );
}
