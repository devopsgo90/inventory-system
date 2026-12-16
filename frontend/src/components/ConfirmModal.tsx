/**
 * ConfirmModal (Phase 7): controlled antd Modal for entity forms and the
 * void dialog. Complements confirmDialog() for cases that need content
 * (inputs, fields) rather than plain text.
 */
import { Modal } from "antd";
import type { ReactNode } from "react";
import { t } from "../lib/locale";

export interface ConfirmModalProps {
  open: boolean;
  title: ReactNode;
  children?: ReactNode;
  okText?: string;
  cancelText?: string;
  danger?: boolean;
  loading?: boolean;
  disabledOk?: boolean;
  onOk: () => void;
  onCancel: () => void;
}

export function ConfirmModal({
  open,
  title,
  children,
  okText = t.common.yes,
  cancelText = t.common.cancel,
  danger,
  loading,
  disabledOk,
  onOk,
  onCancel,
}: ConfirmModalProps) {
  return (
    <Modal
      open={open}
      title={title}
      okText={okText}
      cancelText={cancelText}
      confirmLoading={loading}
      okButtonProps={{ danger, disabled: disabledOk }}
      onOk={onOk}
      onCancel={onCancel}
      centered
      destroyOnHidden
    >
      {children}
    </Modal>
  );
}
