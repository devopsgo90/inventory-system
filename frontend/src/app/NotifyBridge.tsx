/** Installs the antd notification API into the module-level bridge. */
import { App } from "antd";
import { useEffect } from "react";
import { setErrorNotifier } from "./notify";

export function NotifyBridge() {
  const { notification } = App.useApp();
  useEffect(
    () =>
      setErrorNotifier(
        (title, description) =>
          void notification.error({
            message: title,
            description,
            placement: "topRight",
          }),
      ),
    [notification],
  );
  return null;
}
