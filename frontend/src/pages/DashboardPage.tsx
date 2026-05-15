import { useEffect, useState } from 'react';
import {
  AlertOutlined,
  BellOutlined,
  CheckCircleOutlined,
  DatabaseOutlined,
  FileSearchOutlined,
} from '@ant-design/icons';
import { Button, Card, Col, Empty, Progress, Row, Space, Table, Tag, Typography, message } from 'antd';
import dayjs from 'dayjs';
import { getDashboardSummary } from '../api/client';
import MetricCard from '../components/MetricCard';
import type { AppViewKey, NavigationOptions } from '../navigation';
import { sourceTypeMeta } from '../sourceTypes';
import type { DashboardSummary, DistributionItem, Tender } from '../types';

const emptySummary: DashboardSummary = {
  today_new_tenders: 0,
  active_opportunities: 0,
  source_online_rate: 0,
  abnormal_sources: 0,
  degraded_jobs: 0,
  recent_job_total: 0,
  recent_job_failed: 0,
  recent_job_success_rate: 100,
  pending_source_url_reviews: 0,
  source_url_needs_render: 0,
  pending_data_quality_reviews: 0,
  failed_wechat_links: 0,
  failed_attachments: 0,
  total_tenders: 0,
  total_sources: 0,
  active_subscriptions: 0,
  source_type_distribution: [],
  industry_distribution: [],
  region_distribution: [],
  recent_tenders: [],
};

interface DashboardPageProps {
  onNavigate?: (key: AppViewKey, options?: NavigationOptions) => void;
}

export default function DashboardPage({ onNavigate }: DashboardPageProps) {
  const [summary, setSummary] = useState<DashboardSummary>(emptySummary);
  const [loading, setLoading] = useState(false);

  const fetchData = async () => {
    setLoading(true);
    try {
      setSummary(await getDashboardSummary());
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载看板失败');
      setSummary(emptySummary);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  return (
    <Space direction="vertical" size={16} className="page-stack">
      <div className="toolbar dashboard-toolbar">
        <Typography.Text type="secondary">统计来自已入库公告和活跃数据源，刷新后展示最新采集结果。</Typography.Text>
        <Button onClick={fetchData} loading={loading}>
          刷新
        </Button>
      </div>

      <Row gutter={[16, 16]}>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="今日入库公告"
            value={summary.today_new_tenders}
            icon={<FileSearchOutlined />}
            testId="dashboard-today-card"
            onClick={() => onNavigate?.('tenders', { tenderPreset: 'today' })}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard title="有效商机" value={summary.active_opportunities} icon={<CheckCircleOutlined />} onClick={() => onNavigate?.('opportunities')} />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard title="数据源在线率" value={summary.source_online_rate} suffix="%" icon={<DatabaseOutlined />} onClick={() => onNavigate?.('sources', { sourceFilter: 'active' })} />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard title="同步风险" value={summary.abnormal_sources} icon={<AlertOutlined />} onClick={() => onNavigate?.('sources', { sourceFilter: 'abnormal' })} />
        </Col>
      </Row>

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={8}>
          <Card title="三类来源覆盖" bordered={false} loading={loading}>
            <DistributionTable
              items={summary.source_type_distribution}
              labelFormatter={(value) => sourceTypeMeta(value).label}
              countLabel="来源数"
            />
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card title="行业分布" bordered={false} loading={loading}>
            <DistributionTable items={summary.industry_distribution} />
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card title="地区分布" bordered={false} loading={loading}>
            <DistributionTable items={summary.region_distribution} />
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={14}>
          <Card title="最近入库公告" bordered={false} loading={loading}>
            <Table
              size="small"
              pagination={false}
              rowKey="id"
              dataSource={summary.recent_tenders}
              locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
              columns={[
                {
                  title: '项目',
                  dataIndex: 'title',
                  render: (value: string, record: Tender) => (
                    <Button type="link" className="table-title-link" onClick={() => onNavigate?.('tenders', { tenderId: record.id })}>
                      {value}
                    </Button>
                  ),
                },
                { title: '地区', dataIndex: 'region_name', width: 130 },
                {
                  title: '发布时间',
                  dataIndex: 'publish_time',
                  width: 120,
                  render: (value?: string) => (value ? dayjs(value).format('MM-DD') : '-'),
                },
              ]}
            />
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card title="运行摘要" bordered={false} loading={loading} className="dashboard-summary-card">
            <Space direction="vertical" size={12} className="dashboard-summary-stack">
              <div className="dashboard-summary-grid">
                <SummaryStat label="今日入库" value={summary.today_new_tenders} />
                <SummaryStat label="入库公告" value={summary.total_tenders} />
                <SummaryStat label="任务成功率" value={Math.round(summary.recent_job_success_rate ?? 100)} suffix="%" />
                <SummaryStat label="待审原链" value={summary.pending_source_url_reviews} tone={summary.pending_source_url_reviews ? 'danger' : undefined} />
                <SummaryStat label="同步风险" value={summary.abnormal_sources} tone="danger" />
              </div>
              <div className="dashboard-summary-health">
                <div className="dashboard-summary-line">
                  <Typography.Text type="secondary">来源在线率</Typography.Text>
                  <Typography.Text strong>{Math.round(summary.source_online_rate || 0)}%</Typography.Text>
                </div>
                <Progress percent={Math.round(summary.source_online_rate || 0)} showInfo={false} size="small" />
                <div className="dashboard-summary-line">
                  <Typography.Text type="secondary">任务成功率</Typography.Text>
                  <Typography.Text strong>{Math.round(summary.recent_job_success_rate ?? 100)}%</Typography.Text>
                </div>
                <Progress
                  percent={Math.round(summary.recent_job_success_rate ?? 100)}
                  showInfo={false}
                  size="small"
                  status={summary.recent_job_failed > 0 ? 'exception' : 'success'}
                />
                <div className="dashboard-summary-line dashboard-summary-muted-line">
                  <span>数据源 {summary.total_sources}</span>
                  <span>待渲染原链 {summary.source_url_needs_render}</span>
                </div>
              </div>
              <div className="dashboard-summary-recent">
                <div className="dashboard-summary-section-title">最近入库</div>
                {summary.recent_tenders.length ? (
                  <div className="dashboard-summary-list">
                    {summary.recent_tenders.slice(0, 4).map((item) => (
                      <button
                        type="button"
                        key={item.id}
                        className="dashboard-summary-row"
                        onClick={() => onNavigate?.('tenders', { tenderId: item.id })}
                      >
                        <span>{item.title}</span>
                        <em>{item.publish_time ? dayjs(item.publish_time).format('MM-DD') : '-'}</em>
                      </button>
                    ))}
                  </div>
                ) : (
                  <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无最近入库公告" />
                )}
              </div>
              <Space size={[4, 4]} wrap className="dashboard-summary-tags">
                <Tag icon={<DatabaseOutlined />}>来源健康</Tag>
                <Tag icon={<BellOutlined />}>订阅命中</Tag>
                <Tag icon={<FileSearchOutlined />}>公告入库</Tag>
              </Space>
              <div className="dashboard-summary-note">
                <Typography.Text type="secondary">
                  同步数据源时会同时沉淀质量证据，同步风险会综合来源状态、授权失效、最近任务失败和部分失败。
                </Typography.Text>
              </div>
            </Space>
          </Card>
        </Col>
      </Row>
    </Space>
  );
}

function SummaryStat({ label, value, suffix, tone }: { label: string; value: number; suffix?: string; tone?: 'danger' }) {
  return (
    <div className="dashboard-summary-stat" data-tone={tone}>
      <span>{label}</span>
      <strong>{value}{suffix || ''}</strong>
    </div>
  );
}

function DistributionTable({
  items,
  labelFormatter,
  countLabel = '公告数',
}: {
  items: DistributionItem[];
  labelFormatter?: (value: string) => string;
  countLabel?: string;
}) {
  return (
    <Table
      size="small"
      pagination={false}
      rowKey="name"
      dataSource={items}
      locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
      columns={[
        { title: '名称', dataIndex: 'name', render: (value: string) => labelFormatter?.(value) || value },
        { title: countLabel, dataIndex: 'count', width: 120 },
      ]}
    />
  );
}
