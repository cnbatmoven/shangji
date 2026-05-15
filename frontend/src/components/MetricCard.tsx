import { Card, Statistic } from 'antd';
import type { ReactNode } from 'react';

interface MetricCardProps {
  title: string;
  value: number | string;
  suffix?: string;
  icon?: ReactNode;
  onClick?: () => void;
  testId?: string;
}

export default function MetricCard({ title, value, suffix, icon, onClick, testId }: MetricCardProps) {
  return (
    <Card
      className={`metric-card ${onClick ? 'workbench-clickable' : ''}`}
      data-testid={testId}
      bordered={false}
      onClick={onClick}
      role={onClick ? 'button' : undefined}
      tabIndex={onClick ? 0 : undefined}
      onKeyDown={(event) => {
        if (onClick && (event.key === 'Enter' || event.key === ' ')) {
          event.preventDefault();
          onClick();
        }
      }}
    >
      <div className="metric-card-body">
        <Statistic title={title} value={value} suffix={suffix} />
        <div className="metric-icon">{icon}</div>
      </div>
    </Card>
  );
}
