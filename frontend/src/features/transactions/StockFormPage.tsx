/**
 * Stock In / Stock Out form (T-706, T-707) — one shared page:
 * header fields + editable line grid reusing ItemSelect/QuantityInput.
 *
 * - An idempotency key is generated when the form opens and reused for
 *   every submit attempt (FR-TRX-09: retries never duplicate).
 * - Submit is disabled while a post is in flight.
 * - OUT shows available stock per chosen item+warehouse (FR-TRX-10) and
 *   surfaces the server's per-line INSUFFICIENT_STOCK details naming the
 *   item and the available quantity (FR-TRX-04).
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { DeleteOutlined, PlusOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  App,
  Button,
  Card,
  DatePicker,
  Flex,
  Input,
  Select,
  Space,
  Typography,
} from "antd";
import dayjs, { type Dayjs } from "dayjs";
import { useRef, useState } from "react";
import { useController, useForm, type Control } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { z } from "zod";
import { api, ApiError } from "../../api/client";
import type { AvailabilityOut, PagedList, TransactionOut, WarehouseOut } from "../../api/types";
import { ItemSelect } from "../../components/ItemSelect";
import { PageHeader } from "../../components/PageHeader";
import { QuantityInput } from "../../components/QuantityInput";
import { RhfTextField, RhfTextarea } from "../../components/RhfField";
import { t } from "../../lib/locale";

const headerSchema = z.object({
  warehouse_id: z
    .number({ message: t.validation.required })
    .int()
    .min(1, { message: t.validation.required }),
  date: z.custom<Dayjs>((v) => dayjs.isDayjs(v), { message: t.validation.required }),
  reference_no: z.string().max(64).optional(),
  counterparty: z.string().max(150).optional(),
  notes: z.string().max(2000).optional(),
});

type HeaderForm = z.infer<typeof headerSchema>;

interface Line {
  key: string;
  item_id: number | null;
  quantity: number | null;
  notes: string;
}

let lineSeq = 0;
const newLine = (): Line => ({ key: `l${++lineSeq}`, item_id: null, quantity: null, notes: "" });

interface ShortDetail {
  item_id: number;
  sku?: string;
  name?: string;
  requested?: string;
  available?: string;
}

function LineAvailability({ warehouseId, itemId }: { warehouseId: number; itemId: number }) {
  const { data, isFetching } = useQuery({
    queryKey: ["availability", warehouseId, itemId],
    queryFn: ({ signal }) =>
      api
        .get<AvailabilityOut>("/stock/availability", {
          params: { warehouse_id: warehouseId, item_id: itemId },
          signal,
        })
        .then((r) => r.data),
    staleTime: 15_000,
  });
  if (isFetching && !data) return <Typography.Text type="secondary">…</Typography.Text>;
  const qty = data?.quantity ?? "0";
  return (
    <Typography.Text type={Number(qty) > 0 ? "secondary" : "danger"}>
      {t.trx.available}: {qty}
    </Typography.Text>
  );
}

/** RHF-bound warehouse picker (Select needs an explicit bridge). */
function WarehousePicker({ control }: { control: Control<HeaderForm> }) {
  const { field, fieldState } = useController({ control, name: "warehouse_id" });
  const { data: warehouses } = useQuery({
    queryKey: ["warehouses", "options"],
    queryFn: ({ signal }) =>
      api
        .get<PagedList<WarehouseOut>>("/warehouses", {
          params: { page_size: 100, active: true, sort: "name" },
          signal,
        })
        .then((r) => r.data.items),
  });
  return (
    <label className="rhf-field">
      <span className="rhf-field__label">{t.common.warehouse}</span>
      <Select
        data-testid="warehouse-select"
        placeholder={t.stock.filterWarehouse}
        status={fieldState.error ? "error" : undefined}
        value={(field.value as number) > 0 ? (field.value as number) : undefined}
        onChange={(v: number) => field.onChange(v)}
        showSearch
        optionFilterProp="label"
        options={(warehouses ?? []).map((w) => ({ value: w.id, label: `${w.code} — ${w.name}` }))}
      />
      {fieldState.error && <span className="rhf-field__error">{fieldState.error.message}</span>}
    </label>
  );
}

/** RHF-bound date picker; past dates allowed, future blocked (FR-TRX-06). */
function DatePickerField({ control }: { control: Control<HeaderForm> }) {
  const { field, fieldState } = useController({ control, name: "date" });
  return (
    <label className="rhf-field">
      <span className="rhf-field__label">{t.trx.docDate}</span>
      <DatePicker
        style={{ width: "100%" }}
        value={(field.value as Dayjs | undefined) ?? null}
        status={fieldState.error ? "error" : undefined}
        disabledDate={(d) => d.isAfter(dayjs(), "day")}
        onChange={(d) => d && field.onChange(d)}
      />
      {fieldState.error && <span className="rhf-field__error">{fieldState.error.message}</span>}
    </label>
  );
}

export default function StockFormPage({ kind }: { kind: "in" | "out" }) {
  const isOut = kind === "out";
  const navigate = useNavigate();
  const { message } = App.useApp();
  const queryClient = useQueryClient();
  // Generated ONCE per form session — retried posts replay the same key.
  const idempotencyKey = useRef<string>(crypto.randomUUID());
  const [lines, setLines] = useState<Line[]>([newLine()]);
  const [lineError, setLineError] = useState<string | null>(null);
  const [shorts, setShorts] = useState<ShortDetail[]>([]);

  const { control, handleSubmit } = useForm<HeaderForm>({
    resolver: zodResolver(headerSchema),
    defaultValues: {
      warehouse_id: 0,
      date: dayjs(),
      reference_no: "",
      counterparty: "",
      notes: "",
    },
  });
  const warehouseId = useController({ control, name: "warehouse_id" }).field.value as number;

  const post = useMutation({
    mutationFn: (values: HeaderForm) => {
      const body = {
        warehouse_id: values.warehouse_id,
        transaction_date: values.date.format("YYYY-MM-DD"),
        reference_no: values.reference_no?.trim() || null,
        counterparty: values.counterparty?.trim() || null,
        notes: values.notes?.trim() || null,
        lines: lines
          .filter((l) => l.item_id !== null && l.quantity !== null && l.quantity > 0)
          .map((l) => ({
            item_id: l.item_id as number,
            quantity: String(l.quantity),
            notes: l.notes.trim() || null,
          })),
      };
      return api
        .post<TransactionOut>(
          isOut ? "/transactions/stock-out" : "/transactions/stock-in",
          body,
          { headers: { "Idempotency-Key": idempotencyKey.current } },
        )
        .then((r) => r.data);
    },
    onSuccess: (trx) => {
      void message.success(`${t.trx.posted} ${trx.transaction_no}`);
      // Badge + affected grids must reflect the posting immediately (T-711).
      queryClient.invalidateQueries();
      navigate(`/transactions/${trx.id}`);
    },
    onError: (err: unknown) => {
      if (err instanceof ApiError && err.code === "INSUFFICIENT_STOCK") {
        setShorts(err.details as unknown as ShortDetail[]);
      }
    },
  });

  const availableOf = (itemId: number | null): number | undefined => {
    if (itemId === null) return undefined;
    const av = queryClient.getQueryData<AvailabilityOut>([
      "availability",
      warehouseId,
      itemId,
    ]);
    return av ? Number(av.quantity) : undefined;
  };

  function setLine(key: string, patch: Partial<Line>) {
    setLines((prev) => prev.map((l) => (l.key === key ? { ...l, ...patch } : l)));
    setLineError(null);
    setShorts([]);
  }

  function onSubmit(values: HeaderForm) {
    // FR-TRX-05 (client half): >=1 complete line, quantities > 0, no dupes.
    if (lines.length === 0 || lines.every((l) => l.item_id === null)) {
      setLineError(t.trx.atLeastOneLine);
      return;
    }
    if (lines.some((l) => l.item_id === null || !l.quantity || l.quantity <= 0)) {
      setLineError(t.trx.lineIncomplete);
      return;
    }
    const ids = lines.map((l) => l.item_id);
    if (new Set(ids).size !== ids.length) {
      setLineError(t.trx.duplicateItem);
      return;
    }
    if (isOut) {
      const over = lines.filter((l) => {
        const av = availableOf(l.item_id);
        return av !== undefined && (l.quantity ?? 0) > av;
      });
      if (over.length > 0) {
        setShorts(
          over.map((l) => ({
            item_id: l.item_id as number,
            available: String(availableOf(l.item_id)),
          })),
        );
        return;
      }
    }
    setShorts([]);
    post.mutate(values);
  }

  return (
    <>
      <PageHeader title={isOut ? t.trx.outTitle : t.trx.inTitle} />
      <Flex vertical gap={16} style={{ maxWidth: 980 }}>
        {shorts.length > 0 && (
          <Alert
            type="error"
            showIcon
            message={t.errors.saveFailed}
            data-testid="short-alert"
            description={
              <ul style={{ margin: 0, paddingLeft: 18 }}>
                {shorts.map((s) => (
                  <li key={s.item_id}>
                    {s.name ?? s.sku ?? `#${s.item_id}`} — {t.trx.available}:{" "}
                    {s.available ?? "0"}
                  </li>
                ))}
              </ul>
            }
          />
        )}

        <Card title={isOut ? t.trx.outTitle : t.trx.inTitle}>
          <div
            style={{
              display: "grid",
              gap: 12,
              gridTemplateColumns: "repeat(auto-fit,minmax(260px,1fr))",
            }}
          >
            <WarehousePicker control={control} />
            <DatePickerField control={control} />
            <RhfTextField control={control} name="reference_no" label={t.trx.referenceNo} />
            <RhfTextField
              control={control}
              name="counterparty"
              label={isOut ? t.trx.counterpartyOut : t.trx.counterpartyIn}
            />
          </div>
          <RhfTextarea control={control} name="notes" label={t.trx.notes} maxLength={2000} />
        </Card>

        <Card
          title={t.trx.lines}
          extra={
            <Button
              size="small"
              icon={<PlusOutlined />}
              onClick={() => setLines((p) => [...p, newLine()])}
              disabled={post.isPending}
              data-testid="add-line"
            >
              {t.trx.addLine}
            </Button>
          }
        >
          <Flex vertical gap={12} data-testid="line-grid">
            {lines.map((line) => (
              <Flex key={line.key} gap={8} align="flex-start" wrap>
                <div style={{ flex: "2 1 240px" }}>
                  <ItemSelect
                    value={line.item_id}
                    onChange={(v) => setLine(line.key, { item_id: v })}
                    disabled={post.isPending}
                  />
                </div>
                <div style={{ flex: "0 1 140px" }}>
                  <QuantityInput
                    value={line.quantity}
                    onChange={(v) => setLine(line.key, { quantity: v })}
                    disabled={post.isPending}
                    max={isOut ? availableOf(line.item_id) : undefined}
                  />
                  {isOut && warehouseId > 0 && line.item_id !== null && (
                    <LineAvailability warehouseId={warehouseId} itemId={line.item_id} />
                  )}
                </div>
                <div style={{ flex: "1 1 160px" }}>
                  <Input
                    placeholder={t.trx.lineNotes}
                    maxLength={255}
                    value={line.notes}
                    disabled={post.isPending}
                    onChange={(e) => setLine(line.key, { notes: e.target.value })}
                  />
                </div>
                <Button
                  aria-label={t.trx.removeLine}
                  icon={<DeleteOutlined />}
                  disabled={lines.length === 1 || post.isPending}
                  onClick={() => setLines((p) => p.filter((l) => l.key !== line.key))}
                />
              </Flex>
            ))}
            {lineError && <Alert type="warning" showIcon message={lineError} />}
          </Flex>
          <Space style={{ marginTop: 16 }}>
            <Button
              type="primary"
              loading={post.isPending}
              disabled={post.isPending}
              onClick={handleSubmit(onSubmit)}
              data-testid="post-button"
            >
              {post.isPending ? t.trx.posting : isOut ? t.trx.postOut : t.trx.postIn}
            </Button>
            <Button onClick={() => navigate(-1)} disabled={post.isPending}>
              {t.common.cancel}
            </Button>
          </Space>
        </Card>
      </Flex>
    </>
  );
}
