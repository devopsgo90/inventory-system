/** PageHeader (T-608) and the Phase-7 placeholder page. */
import { Button, Flex, Result, Typography } from "antd";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { t } from "../lib/locale";

export interface PageHeaderProps {
  title: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
}

export function PageHeader({ title, subtitle, actions }: PageHeaderProps) {
  return (
    <Flex
      align="flex-start"
      justify="space-between"
      gap={16}
      style={{ marginBottom: 16 }}
      wrap
    >
      <div>
        <Typography.Title level={3} style={{ margin: 0 }}>
          {title}
        </Typography.Title>
        {subtitle && <Typography.Text type="secondary">{subtitle}</Typography.Text>}
      </div>
      {actions && (
        <Flex gap={8} wrap>
          {actions}
        </Flex>
      )}
    </Flex>
  );
}

/** Stands in until the Phase-7 screen is built for the route. */
export function PlaceholderPage({ title }: { title: ReactNode }) {
  return (
    <>
      <PageHeader title={title} />
      <Result
        icon={false}
        title={title}
        subTitle={t.pages.underConstruction}
        extra={
          <Link to="/">
            <Button>{t.common.back}</Button>
          </Link>
        }
      />
    </>
  );
}
