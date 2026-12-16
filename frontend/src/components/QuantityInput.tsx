/** QuantityInput (T-608): whole-number stock quantity input. */
import { InputNumber } from "antd";

export interface QuantityInputProps {
  value?: number | null;
  onChange?: (value: number | null) => void;
  min?: number;
  max?: number;
  disabled?: boolean;
  status?: "error" | "warning";
  placeholder?: string;
}

export function QuantityInput({
  value,
  onChange,
  min = 1,
  max,
  disabled,
  status,
  placeholder,
}: QuantityInputProps) {
  return (
    <InputNumber
      style={{ width: "100%" }}
      min={min}
      max={max}
      precision={0}
      disabled={disabled}
      status={status}
      placeholder={placeholder}
      value={value ?? null}
      onChange={(v) => onChange?.(typeof v === "number" ? Math.trunc(v) : null)}
    />
  );
}
