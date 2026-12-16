/**
 * ExportButton (T-608): calls an /exports/* endpoint and triggers the
 * browser download. Visibility should be gated by the feature page
 * (permission `report:export`), same as any other action button.
 */
import { DownloadOutlined } from "@ant-design/icons";
import { App, Button } from "antd";
import { useState, type ReactNode } from "react";
import { downloadFile } from "../api/download";
import { toApiError } from "../api/client";
import { t } from "../lib/locale";

export interface ExportButtonProps {
  /** Path under /api/v1, e.g. "/exports/items". */
  path: string;
  params?: Record<string, unknown>;
  /** Used until Content-Disposition says otherwise. */
  filename: string;
  children?: ReactNode;
  disabled?: boolean;
}

export function ExportButton({
  path,
  params,
  filename,
  children,
  disabled,
}: ExportButtonProps) {
  const { message } = App.useApp();
  const [busy, setBusy] = useState(false);

  async function onClick() {
    setBusy(true);
    try {
      const name = await downloadFile(path, params, filename);
      void message.success(`${t.export.started} ${name}`);
    } catch (err) {
      const e = toApiError(err);
      void message.error(`${t.export.failed}: ${e.message}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Button
      icon={<DownloadOutlined />}
      loading={busy}
      disabled={disabled}
      onClick={() => void onClick()}
    >
      {children ?? t.export.button}
    </Button>
  );
}
