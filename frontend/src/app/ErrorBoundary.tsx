/** Global error boundary (T-609): never show a white screen. */
import { Button, Result } from "antd";
import { Component, type ErrorInfo, type ReactNode } from "react";
import { t } from "../lib/locale";

interface State {
  error: Error | null;
}

export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("Uncaught render error:", error, info.componentStack);
  }

  render(): ReactNode {
    if (this.state.error) {
      return (
        <Result
          status="error"
          title={t.pages.errorTitle}
          subTitle={t.pages.errorText}
          extra={
            <Button
              type="primary"
              onClick={() => {
                this.setState({ error: null });
                window.location.assign("/");
              }}
            >
              {t.common.retry}
            </Button>
          }
        />
      );
    }
    return this.props.children;
  }
}
