/** 403 / 404 pages (T-605). */
import { Button, Result } from "antd";
import { useNavigate } from "react-router-dom";
import { t } from "../../lib/locale";

export function ForbiddenPage() {
  const navigate = useNavigate();
  return (
    <Result
      status="403"
      title={t.pages.forbiddenTitle}
      subTitle={t.pages.forbiddenText}
      extra={
        <Button type="primary" onClick={() => navigate("/")}>
          {t.common.back}
        </Button>
      }
    />
  );
}

export function NotFoundPage() {
  const navigate = useNavigate();
  return (
    <Result
      status="404"
      title={t.pages.notFoundTitle}
      subTitle={t.pages.notFoundText}
      extra={
        <Button type="primary" onClick={() => navigate("/")}>
          {t.common.back}
        </Button>
      }
    />
  );
}
