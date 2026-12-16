/**
 * ItemSelect (T-608): debounced remote search over /items. Works as a
 * controlled input (value = item id) so react-hook-form Controller can
 * wrap it, or standalone.
 */
import { useQuery } from "@tanstack/react-query";
import { Select } from "antd";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { ItemOut, PagedList } from "../api/types";
import { t } from "../lib/locale";

const DEBOUNCE_MS = 300;

export interface ItemSelectProps {
  value?: number | null;
  onChange?: (value: number | null) => void;
  placeholder?: string;
  disabled?: boolean;
  status?: "error" | "warning";
  allowClear?: boolean;
}

export function ItemSelect({
  value,
  onChange,
  placeholder,
  disabled,
  status,
  allowClear = true,
}: ItemSelectProps) {
  const [search, setSearch] = useState("");
  const [term, setTerm] = useState("");

  useEffect(() => {
    const timer = setTimeout(() => setTerm(search.trim()), DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [search]);

  const { data, isFetching } = useQuery({
    queryKey: ["item-select", term],
    queryFn: ({ signal }) =>
      api
        .get<PagedList<ItemOut>>("/items", {
          params: {
            search: term || undefined,
            active: true,
            page_size: 20,
            sort: "name",
          },
          signal,
        })
        .then((r) => r.data),
  });

  return (
    <Select
      showSearch
      filterOption={false}
      allowClear={allowClear}
      disabled={disabled}
      status={status}
      placeholder={placeholder ?? t.itemSelect.placeholder}
      value={value ?? undefined}
      onSearch={setSearch}
      onChange={(v) => onChange?.(typeof v === "number" ? v : null)}
      onClear={() => onChange?.(null)}
      loading={isFetching}
      notFoundContent={isFetching ? t.common.loading : t.itemSelect.empty}
      popupMatchSelectWidth={false}
      style={{ width: "100%" }}
      options={(data?.items ?? []).map((item) => ({
        value: item.id,
        label: `${item.sku} — ${item.name}`,
      }))}
    />
  );
}
