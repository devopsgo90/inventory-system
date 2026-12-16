/** ConfirmDialog (T-608): the one confirm modal style for destructive actions. */
import { ExclamationCircleOutlined } from "@ant-design/icons";
import { Modal } from "antd";
import { t } from "../lib/locale";

export interface ConfirmOptions {
  title: string;
  content?: string;
  danger?: boolean;
  onOk: () => void | Promise<void>;
}

export function confirmDialog({ title, content, danger, onOk }: ConfirmOptions) {
  Modal.confirm({
    title,
    content,
    icon: <ExclamationCircleOutlined />,
    okText: t.common.yes,
    cancelText: t.common.cancel,
    okButtonProps: danger ? { danger: true } : undefined,
    centered: true,
    onOk,
  });
}
