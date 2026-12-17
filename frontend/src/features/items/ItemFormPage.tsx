/**
 * Item form (T-704): create and edit in one component (FR-ITEM-01).
 * SKU stays editable while locked in by the server once transactions
 * exist (FR-ITEM-06); the field error from the API is surfaced.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { App, Avatar, Button, Card, Space, Spin } from "antd";
import { PictureOutlined } from "@ant-design/icons";
import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { api, ApiError } from "../../api/client";
import type {
  CategoryOut,
  ItemDetail as ItemDetailT,
  ItemOut,
  PagedList,
} from "../../api/types";
import { PageHeader } from "../../components/PageHeader";
import {
  RhfNumber,
  RhfSelect,
  RhfTextarea,
  RhfTextField,
} from "../../components/RhfField";
import { t } from "../../lib/locale";
import {
  PhotoTooBigError,
  imageFileToPhoto,
  invalidateItemPhoto,
  useItemPhotoUrl,
} from "./photoUtils";

const skuPattern = /^[A-Za-z0-9][A-Za-z0-9._/-]*$/;

const itemSchema = z.object({
  sku: z
    .string()
    .min(1, { message: t.validation.required })
    .max(50)
    .regex(skuPattern, { message: t.validation.skuPattern }),
  barcode: z
    .string()
    .max(64)
    .optional()
    .refine((v) => !v || v.trim().length === 0 || v.trim().length >= 3, {
      message: t.validation.barcodeLength,
    }),
  name: z.string().min(1, { message: t.validation.required }).max(200),
  description: z.string().max(2000).optional(),
  category_id: z
    .number({ message: t.validation.required })
    .int()
    .min(1, { message: t.validation.required }),
  unit: z.string().min(1, { message: t.validation.required }).max(20),
  min_stock: z
    .number({ message: t.validation.invalidNumber })
    .int()
    .min(0, { message: t.validation.minZero })
    .max(999999999),
});

type ItemForm = z.infer<typeof itemSchema>;

const blankForm: ItemForm = {
  sku: "",
  barcode: "",
  name: "",
  description: "",
  category_id: 0,
  unit: "",
  min_stock: 0,
};

function fromDetail(d: ItemDetailT): ItemForm {
  return {
    sku: d.sku,
    barcode: d.barcode ?? "",
    name: d.name,
    description: d.description ?? "",
    category_id: d.category.id,
    unit: d.unit,
    min_stock: Number(d.min_stock),
  };
}

export default function ItemFormPage() {
  const { id } = useParams();
  const editing = id !== undefined;
  const itemId = Number(id);
  const navigate = useNavigate();
  const { message } = App.useApp();
  const queryClient = useQueryClient();

  // Photo state (post-v1): new upload wins over the stored one; removal is
  // applied after the item save so item and photo stay consistent.
  const [photoB64, setPhotoB64] = useState<string | null>(null);
  const [photoRemoved, setPhotoRemoved] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  async function onPickPhoto(file: File | undefined) {
    if (!file) return;
    try {
      setPhotoB64(await imageFileToPhoto(file));
      setPhotoRemoved(false);
    } catch (err) {
      setPhotoB64(null);
      void message.error(
        err instanceof PhotoTooBigError ? t.item.photoTooBig : t.item.photoBadType,
      );
    }
  }

  const { data: current } = useQuery({
    queryKey: ["item", itemId],
    queryFn: ({ signal }) =>
      api.get<ItemDetailT>(`/items/${itemId}`, { signal }).then((r) => r.data),
    enabled: editing,
  });

  const existingPhotoUrl = useItemPhotoUrl(
    itemId,
    editing && !!current?.has_photo && !photoRemoved && !photoB64,
  );

  const { data: categories } = useQuery({
    queryKey: ["categories", "options"],
    queryFn: ({ signal }) =>
      api
        .get<PagedList<CategoryOut>>("/categories", {
          params: { page_size: 100, sort: "name" },
          signal,
        })
        .then((r) => r.data.items),
  });

  const { control, handleSubmit, setError, reset } = useForm<ItemForm>({
    resolver: zodResolver(itemSchema),
    defaultValues: blankForm,
  });

  // Adopt detail values as soon as the GET resolves.
  useEffect(() => {
    if (editing && current) reset(fromDetail(current));
  }, [editing, current, reset]);

  const save = useMutation({
    mutationFn: async (values: ItemForm) => {
      const body = {
        sku: values.sku.trim(),
        barcode: values.barcode?.trim() || null,
        name: values.name.trim(),
        description: values.description?.trim() || null,
        category_id: values.category_id,
        unit: values.unit.trim(),
        min_stock: String(values.min_stock),
      };
      const saved = editing
        ? (await api.patch<ItemOut>(`/items/${itemId}`, body)).data
        : (await api.post<ItemOut>("/items", body)).data;
      if (photoB64) {
        await api.put(`/items/${saved.id}/photo`, {
          data: photoB64,
          content_type: "image/jpeg",
        });
        invalidateItemPhoto(saved.id);
      } else if (photoRemoved && editing) {
        try {
          await api.delete(`/items/${saved.id}/photo`);
        } catch {
          /* already gone */
        }
        invalidateItemPhoto(saved.id);
      }
      return saved;
    },
    onSuccess: (item) => {
      void message.success(editing ? t.master.saved : t.master.created);
      queryClient.invalidateQueries({ queryKey: ["table", "/items"] });
      queryClient.invalidateQueries({ queryKey: ["item", item.id] });
      navigate(`/items/${item.id}`);
    },
    onError: (err: unknown) => {
      if (err instanceof ApiError) {
        if (["BAD_REQUEST", "NOT_FOUND"].includes(err.code) && photoB64) {
          void message.warning(t.item.photoFailed);
        }
        for (const [field, msg] of Object.entries(err.fieldErrors)) {
          if (
            field === "sku" ||
            field === "barcode" ||
            field === "name" ||
            field === "unit" ||
            field === "min_stock" ||
            field === "category_id"
          ) {
            setError(field as keyof ItemForm, { message: msg });
          }
        }
      }
    },
  });

  if (editing && current === undefined) {
    return (
      <div style={{ display: "flex", justifyContent: "center", padding: 48 }}>
        <Spin />
      </div>
    );
  }

  const categoryOptions = (categories ?? [])
    .filter((c) => c.is_active || c.id === current?.category.id)
    .map((c) => ({ value: c.id, label: `${c.code} — ${c.name}` }));

  return (
    <>
      <PageHeader title={editing ? t.item.editTitle : t.item.createTitle} />
      <Card style={{ maxWidth: 720 }}>
        <form
          onSubmit={handleSubmit((v) => save.mutate(v))}
          style={{ display: "grid", gap: 12 }}
          data-testid="item-form"
        >
          <RhfTextField
            control={control}
            name="sku"
            label={t.item.sku}
            helpOverride={editing ? t.item.skuLockedHint : undefined}
          />
          <RhfTextField control={control} name="name" label={t.common.name} />
          <RhfTextField control={control} name="barcode" label={t.item.barcode} />
          <RhfSelect
            control={control}
            name="category_id"
            label={t.common.category}
            options={categoryOptions}
          />
          <RhfTextField control={control} name="unit" label={t.common.unit} />
          <RhfNumber control={control} name="min_stock" label={t.item.minStock} min={0} />
          <RhfTextarea
            control={control}
            name="description"
            label={t.common.description}
            maxLength={2000}
          />
          <div>
            <div style={{ marginBottom: 8 }}>{t.item.photo}</div>
            <Space align="start" size={16} wrap>
              {photoB64 ? (
                <img
                  src={`data:image/jpeg;base64,${photoB64}`}
                  alt=""
                  width={96}
                  height={96}
                  style={{ objectFit: "cover", borderRadius: 6 }}
                  data-testid="photo-preview"
                />
              ) : existingPhotoUrl ? (
                <img
                  src={existingPhotoUrl}
                  alt=""
                  width={96}
                  height={96}
                  style={{ objectFit: "cover", borderRadius: 6 }}
                  data-testid="photo-preview"
                />
              ) : (
                <Avatar shape="square" size={96} icon={<PictureOutlined />} />
              )}
              <Space direction="vertical">
                <input
                  ref={fileRef}
                  type="file"
                  accept="image/*"
                  style={{ display: "none" }}
                  data-testid="photo-input"
                  onChange={(e) => {
                    void onPickPhoto(e.target.files?.[0]);
                    e.target.value = "";
                  }}
                />
                <Button onClick={() => fileRef.current?.click()}>
                  {t.item.photoPick}
                </Button>
                {(photoB64 || (editing && current?.has_photo && !photoRemoved)) && (
                  <Button
                    danger
                    onClick={() => {
                      setPhotoB64(null);
                      setPhotoRemoved(true);
                    }}
                  >
                    {t.item.photoRemove}
                  </Button>
                )}
                <div style={{ fontSize: 12, color: "#999" }}>{t.item.photoHint}</div>
              </Space>
            </Space>
          </div>
          <Space>
            <Button type="primary" htmlType="submit" loading={save.isPending}>
              {t.common.save}
            </Button>
            <Button onClick={() => navigate(editing ? `/items/${itemId}` : "/items")}>
              {t.common.cancel}
            </Button>
          </Space>
        </form>
      </Card>
    </>
  );
}
