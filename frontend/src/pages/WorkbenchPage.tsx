import { useEffect, useMemo, useState } from 'react';
import type { KeyboardEvent, ReactNode } from 'react';
import {
  AlertOutlined,
  BellOutlined,
  ClockCircleOutlined,
  DatabaseOutlined,
  FileSearchOutlined,
  ProjectOutlined,
  ReloadOutlined,
  SyncOutlined,
  TeamOutlined,
} from '@ant-design/icons';
import { Button, Card, Col, Empty, Progress, Row, Space, Tag, Typography, message } from 'antd';
import dayjs from 'dayjs';
import { getDashboardSummary, listJobs, listOpportunities, listSources } from '../api/client';
import type { AppViewKey, NavigationOptions } from '../navigation';
import type { DashboardSummary, Job, Opportunity, OpportunityStatus, Tender, TenderSource } from '../types';
import {
  getJobFailureCount,
  isJobDegraded,
  isSourceAbnormal,
  operationalRiskCount,
  pendingWorkbenchDataCount,
  sourceNeedsAuthorization,
} from '../workbenchHealth';

interface WorkbenchPageProps {
  onNavigate?: (key: AppViewKey, options?: NavigationOptions) => void;
}

interface WorkbenchTask {
  key: string;
  title: string;
  meta: string;
  tag: string;
  tagColor: string;
  time?: string;
  target: AppViewKey;
  targetOptions?: NavigationOptions;
}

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

const flowColumns: Array<{ status: OpportunityStatus; label: string; color: string }> = [
  { status: 'new', label: '新发现', color: 'blue' },
  { status: 'followed', label: '已关注', color: 'gold' },
  { status: 'evaluating', label: '评估中', color: 'purple' },
  { status: 'preparing_bid', label: '准备投标', color: 'geekblue' },
];

const closedStatuses: OpportunityStatus[] = ['abandoned', 'won', 'lost'];
const closedStatusLabels: Partial<Record<OpportunityStatus, string>> = {
  abandoned: '已放弃',
  won: '已中标',
  lost: '未中标',
};

export default function WorkbenchPage({ onNavigate }: WorkbenchPageProps) {
  const [summary, setSummary] = useState<DashboardSummary>(emptySummary);
  const [opportunities, setOpportunities] = useState<Opportunity[]>([]);
  const [dueOpportunities, setDueOpportunities] = useState<Opportunity[]>([]);
  const [sources, setSources] = useState<TenderSource[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(false);

  const fetchData = async () => {
    setLoading(true);
    try {
      const [nextSummary, nextOpportunities, nextDueOpportunities, nextSources, nextJobs] = await Promise.all([
        getDashboardSummary(),
        listOpportunities({ page: 1, page_size: 40, include_ignored: false }),
        listOpportunities({ page: 1, page_size: 12, include_ignored: false, reminder_due: true }),
        listSources(),
        listJobs(8),
      ]);
      setSummary(nextSummary);
      setOpportunities(nextOpportunities.items);
      setDueOpportunities(nextDueOpportunities.items);
      setSources(nextSources);
      setJobs(nextJobs.items);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载工作台失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const dueSoonOpportunities = useMemo(
    () => opportunities.filter((item) => isActiveOpportunity(item) && isDeadlineWithinDays(item, 7)),
    [opportunities],
  );
  const dueOpportunityCount = useMemo(
    () => new Set([...dueSoonOpportunities, ...dueOpportunities].map((item) => item.id)).size,
    [dueSoonOpportunities, dueOpportunities],
  );
  const abnormalSources = useMemo(() => sources.filter(isSourceAbnormal), [sources]);
  const activeSourceCount = sources.filter((item) => !isSourceAbnormal(item)).length;
  const authRequiredCount = sources.filter(sourceNeedsAuthorization).length;
  const latestJob = jobs[0];
  const dataPendingCount = pendingWorkbenchDataCount(summary);
  const riskCount = operationalRiskCount(summary, jobs);
  const tasks = useMemo(
    () => buildTasks(summary, dueOpportunities, dueSoonOpportunities, abnormalSources, jobs),
    [summary, dueOpportunities, dueSoonOpportunities, abnormalSources, jobs],
  );
  const brandDynamics = useMemo(() => buildBrandDynamics(summary.recent_tenders), [summary.recent_tenders]);
  const primaryFlowColumn = flowColumns[0];
  const primaryFlowItems = useMemo(
    () => opportunities.filter((item) => item.status === primaryFlowColumn.status).slice(0, 3),
    [opportunities, primaryFlowColumn.status],
  );
  const secondaryFlowColumns = useMemo(
    () =>
      flowColumns.slice(1).map((column) => ({
        column,
        items: opportunities.filter((item) => item.status === column.status).slice(0, 2),
      })),
    [opportunities],
  );
  const navigate = (key: AppViewKey, options?: NavigationOptions) => onNavigate?.(key, options);

  return (
    <Space direction="vertical" size={16} className="page-stack workbench-page">
      <section className="workbench-hero">
        <div>
          <Typography.Title level={3} className="workbench-title">
            商机工作台
          </Typography.Title>
          <Typography.Text type="secondary">
            今日需要关注的入库公告、截止提醒和同步风险
          </Typography.Text>
        </div>
        <Space className="workbench-hero-actions">
          <Tag icon={<SyncOutlined />} color={latestJobStatusColor(latestJob)}>
            {latestJob ? `最近同步 ${latestJobStatusLabel(latestJob)}` : '等待同步'}
          </Tag>
          <Typography.Text type="secondary">{dayjs().format('YYYY-MM-DD HH:mm')}</Typography.Text>
          <Button icon={<ReloadOutlined />} loading={loading} onClick={fetchData}>
            刷新
          </Button>
        </Space>
      </section>

      <Row gutter={[14, 14]}>
        <Col xs={24} sm={12} xl={6}>
          <WorkbenchMetric
            title="今日入库"
            value={summary.today_new_tenders}
            icon={<FileSearchOutlined />}
            tone="primary"
            testId="workbench-today-card"
            onClick={() => navigate('tenders', { tenderPreset: 'today' })}
          />
        </Col>
        <Col xs={24} sm={12} xl={6}>
          <WorkbenchMetric title="即将截止" value={dueOpportunityCount} icon={<ClockCircleOutlined />} tone="warning" onClick={() => navigate('opportunities', { opportunityQuery: { reminder_due: true } })} />
        </Col>
        <Col xs={24} sm={12} xl={6}>
          <WorkbenchMetric title="待处理数据" value={dataPendingCount} icon={<DatabaseOutlined />} tone="success" onClick={() => navigate('jobs')} />
        </Col>
        <Col xs={24} sm={12} xl={6}>
          <WorkbenchMetric title="同步风险" value={riskCount} icon={<AlertOutlined />} tone="danger" onClick={() => navigate('sources', { sourceFilter: 'abnormal' })} />
        </Col>
      </Row>

      <Row gutter={[14, 14]}>
        <Col xs={24} xl={9}>
          <Card
            className="workbench-panel"
            title={<PanelTitle icon={<BellOutlined />} title="今日待办" />}
            extra={<Button type="link" size="small" onClick={() => onNavigate?.('opportunities')}>去处理</Button>}
            loading={loading && !tasks.length}
          >
            {tasks.length ? (
              <div className="workbench-task-list">
                {tasks.map((item) => (
                  <div className="workbench-task-item workbench-clickable" key={item.key} {...interactiveProps(() => navigate(item.target, item.targetOptions))}>
                    <div className="workbench-task-main">
                      <Tag color={item.tagColor}>{item.tag}</Tag>
                      <Typography.Text strong ellipsis>
                        {item.title}
                      </Typography.Text>
                      <Typography.Text type="secondary" className="workbench-task-meta">
                        {item.meta}
                      </Typography.Text>
                    </div>
                    {item.time ? <span className="workbench-time-chip">{item.time}</span> : null}
                  </div>
                ))}
              </div>
            ) : (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无待处理事项" />
            )}
          </Card>
        </Col>

        <Col xs={24} xl={15}>
          <Card
            className="workbench-panel"
            title={<PanelTitle icon={<ProjectOutlined />} title="商机流转" />}
            extra={<Button type="link" size="small" onClick={() => onNavigate?.('opportunities')}>查看全部</Button>}
            loading={loading && !opportunities.length}
          >
            <div className="workbench-flow-layout">
              <section className="workbench-flow-primary">
                <div className="workbench-flow-head">
                  <Tag color={primaryFlowColumn.color}>{primaryFlowColumn.label}</Tag>
                  <Typography.Text type="secondary" className="workbench-flow-count">
                    {primaryFlowItems.length}
                  </Typography.Text>
                </div>
                <div className="workbench-flow-card-list">
                  {primaryFlowItems.length ? (
                    primaryFlowItems.map((item) => (
                      <OpportunityMiniCard key={item.id} opportunity={item} onClick={() => navigate('opportunities', { opportunityId: item.id })} />
                    ))
                  ) : (
                    <div className="workbench-empty-mini">暂无</div>
                  )}
                </div>
              </section>
              <div className="workbench-flow-side">
                {secondaryFlowColumns.map(({ column, items }) => (
                  <section className="workbench-flow-summary" key={column.status}>
                    <div className="workbench-flow-head">
                      <Tag color={column.color}>{column.label}</Tag>
                      <Typography.Text type="secondary" className="workbench-flow-count">
                        {items.length}
                      </Typography.Text>
                    </div>
                    {items.length ? (
                      <div className="workbench-flow-summary-list">
                        {items.map((item) => (
                          <OpportunitySummaryRow key={item.id} opportunity={item} onClick={() => navigate('opportunities', { opportunityId: item.id })} />
                        ))}
                      </div>
                    ) : (
                      <div className="workbench-flow-summary-empty">暂无</div>
                    )}
                  </section>
                ))}
              </div>
            </div>
          </Card>
        </Col>
      </Row>

      <Row gutter={[14, 14]}>
        <Col xs={24} lg={8}>
          <Card
            className="workbench-panel"
            title={<PanelTitle icon={<ClockCircleOutlined />} title="截止提醒" />}
            extra={<Button type="link" size="small" onClick={() => onNavigate?.('opportunities')}>提醒设置</Button>}
            loading={loading && !dueSoonOpportunities.length}
          >
            <DeadlineList items={dueSoonOpportunities.slice(0, 6)} onOpen={(item) => navigate('opportunities', { opportunityId: item.id })} />
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card
            className="workbench-panel"
            title={<PanelTitle icon={<TeamOutlined />} title="重点企业动态" />}
            extra={<Button type="link" size="small" onClick={() => onNavigate?.('tenders')}>进商机库</Button>}
            loading={loading && !brandDynamics.length}
          >
            <div className="workbench-row-list">
          {brandDynamics.length ? (
            brandDynamics.slice(0, 7).map((item) => (
              <div className="workbench-row workbench-clickable" key={item.name} {...interactiveProps(() => navigate('tenders', { tenderQuery: { brand: item.name, scope: 'all' } }))}>
                <div>
                  <Typography.Text strong ellipsis>
                        {displayText(item.name, '未知企业')}
                  </Typography.Text>
                  <Typography.Text type="secondary" className="workbench-row-sub">
                        {displayText(item.region, '全国')} · 最近 {item.latest ? dayjs(item.latest).format('MM-DD') : '未知'}
                  </Typography.Text>
                </div>
                <Tag color="blue">新增 {item.count}</Tag>
              </div>
                ))
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无企业动态" />
              )}
            </div>
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card
            className="workbench-panel"
            title={<PanelTitle icon={<DatabaseOutlined />} title="数据源健康度" />}
            extra={<Button type="link" size="small" onClick={() => onNavigate?.('sources')}>管理数据源</Button>}
            loading={loading && !sources.length}
          >
            <Space direction="vertical" size={14} className="workbench-health">
              <div>
                <div className="workbench-health-line">
                  <Typography.Text strong>公开源在线率</Typography.Text>
                  <Typography.Text strong>{Math.round(summary.source_online_rate || 0)}%</Typography.Text>
                </div>
                <Progress percent={Math.round(summary.source_online_rate || 0)} showInfo={false} size="small" />
              </div>
              <div>
                <div className="workbench-health-line">
                  <Typography.Text strong>近24小时任务成功率</Typography.Text>
                  <Typography.Text strong>{Math.round(summary.recent_job_success_rate ?? 100)}%</Typography.Text>
                </div>
                <Progress
                  percent={Math.round(summary.recent_job_success_rate ?? 100)}
                  showInfo={false}
                  size="small"
                  status={summary.recent_job_failed > 0 ? 'exception' : 'success'}
                />
              </div>
              <div className="workbench-health-grid">
                <HealthStat label="可用来源" value={activeSourceCount} color="green" onClick={() => navigate('sources', { sourceFilter: 'active' })} />
                <HealthStat label="待授权" value={authRequiredCount} color="gold" onClick={() => navigate('sources', { sourceFilter: 'auth-required' })} />
                <HealthStat label="同步风险" value={riskCount} color="red" onClick={() => navigate('sources', { sourceFilter: 'abnormal' })} />
                <HealthStat label="待渲染原链" value={summary.source_url_needs_render} color="blue" onClick={() => navigate('source-reviews')} />
              </div>
              {abnormalSources.slice(0, 3).map((item) => (
                <div className="workbench-source-alert workbench-clickable" key={item.id} {...interactiveProps(() => navigate('sources', { sourceFilter: 'abnormal', sourceId: item.id }))}>
                  <Typography.Text ellipsis>{displayText(item.name, '未知数据源')}</Typography.Text>
                  <Tag color="red">{item.last_run_status || `失败 ${item.failure_count}`}</Tag>
                </div>
              ))}
            </Space>
          </Card>
        </Col>
      </Row>
    </Space>
  );
}

function WorkbenchMetric({
  title,
  value,
  icon,
  tone,
  testId,
  onClick,
}: {
  title: string;
  value: number;
  icon: ReactNode;
  tone: 'primary' | 'warning' | 'success' | 'danger';
  testId?: string;
  onClick?: () => void;
}) {
  return (
    <Card
      className={`workbench-metric workbench-metric-${tone} ${onClick ? 'workbench-clickable' : ''}`}
      data-testid={testId}
      {...interactiveProps(onClick)}
    >
      <div className="workbench-metric-body">
        <div>
          <Typography.Text type="secondary">{title}</Typography.Text>
          <div className="workbench-metric-value">{value}</div>
        </div>
        <div className="workbench-metric-icon">{icon}</div>
      </div>
    </Card>
  );
}

function PanelTitle({ icon, title }: { icon: ReactNode; title: string }) {
  return (
    <Space size={8}>
      {icon}
      <span>{title}</span>
    </Space>
  );
}

function OpportunityMiniCard({ opportunity, onClick }: { opportunity: Opportunity; onClick?: () => void }) {
  const tender = opportunity.tender;
  const title = displayText(tender?.title || opportunity.note, '未命名商机');
  return (
    <article className={`workbench-flow-card ${onClick ? 'workbench-clickable' : ''}`} {...interactiveProps(onClick)}>
      <Typography.Text strong ellipsis className="workbench-flow-card-title">
        {title}
      </Typography.Text>
      <Typography.Text type="secondary" className="workbench-row-sub">
        {displayText(tender?.buyer_name || tender?.source_name, '未知客户')}
      </Typography.Text>
      <div className="workbench-card-foot">
        <Typography.Text type="secondary" className="workbench-flow-region">
          {displayText(tender?.region_name, '全国')}
        </Typography.Text>
        <span className="workbench-deadline-pill">{deadlineLabel(tender?.bid_deadline)}</span>
      </div>
    </article>
  );
}

function OpportunitySummaryRow({ opportunity, onClick }: { opportunity: Opportunity; onClick?: () => void }) {
  const tender = opportunity.tender;
  return (
    <div className={`workbench-flow-summary-row ${onClick ? 'workbench-clickable' : ''}`} {...interactiveProps(onClick)}>
      <Typography.Text ellipsis>{displayText(tender?.title || opportunity.note, '未命名商机')}</Typography.Text>
      <span className="workbench-deadline-pill">{deadlineLabel(tender?.bid_deadline)}</span>
    </div>
  );
}

function DeadlineList({ items, onOpen }: { items: Opportunity[]; onOpen?: (item: Opportunity) => void }) {
  if (!items.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无 7 天内截止商机" />;
  }

  const groups = [
    { title: '今天', items: items.filter((item) => daysUntil(item.tender?.bid_deadline) <= 0) },
    { title: '3 天内', items: items.filter((item) => daysUntil(item.tender?.bid_deadline) > 0 && daysUntil(item.tender?.bid_deadline) <= 3) },
    { title: '本周', items: items.filter((item) => daysUntil(item.tender?.bid_deadline) > 3) },
  ].filter((group) => group.items.length);

  return (
    <div className="workbench-row-list">
      {groups.map((group) => (
        <section className="workbench-deadline-group" key={group.title}>
          <Typography.Text type="secondary">{group.title}</Typography.Text>
          {group.items.map((item) => (
            <div className={`workbench-row ${onOpen ? 'workbench-clickable' : ''}`} key={item.id} {...interactiveProps(() => onOpen?.(item))}>
              <Typography.Text strong ellipsis>
                {displayText(item.tender?.title || item.note, '未命名商机')}
              </Typography.Text>
              <span className="workbench-time-chip">{deadlineLabel(item.tender?.bid_deadline)}</span>
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}

function HealthStat({ label, value, color, onClick }: { label: string; value: number; color: string; onClick?: () => void }) {
  return (
    <div className={`workbench-health-stat ${onClick ? 'workbench-clickable' : ''}`} data-tone={color} {...interactiveProps(onClick)}>
      <span className="workbench-health-label">{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function interactiveProps(onClick?: () => void) {
  if (!onClick) return {};
  return {
    role: 'button',
    tabIndex: 0,
    onClick,
    onKeyDown: (event: KeyboardEvent<HTMLElement>) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        onClick();
      }
    },
  };
}

function buildTasks(
  summary: DashboardSummary,
  reminderItems: Opportunity[],
  dueSoonItems: Opportunity[],
  abnormalSources: TenderSource[],
  jobs: Job[],
): WorkbenchTask[] {
  const tasks: WorkbenchTask[] = [];
  if (summary.pending_source_url_reviews > 0) {
    tasks.push({
      key: 'source-url-reviews',
      title: '原公告链接待确认',
      meta: `${summary.pending_source_url_reviews} 条公告需要在同步流程中复核真实详情页`,
      tag: '原链',
      tagColor: 'volcano',
      target: 'source-reviews',
    });
  }
  if (summary.pending_data_quality_reviews > 0) {
    tasks.push({
      key: 'data-quality-reviews',
      title: '公告字段待修正',
      meta: `${summary.pending_data_quality_reviews} 条公告存在发布时间、类型或字段异常`,
      tag: '字段',
      tagColor: 'orange',
      target: 'jobs',
    });
  }
  if (summary.failed_wechat_links > 0) {
    tasks.push({
      key: 'wechat-source-failures',
      title: '公众号文章寻源失败',
      meta: `${summary.failed_wechat_links} 条公众号文章需要继续寻源或人工确认`,
      tag: '微信',
      tagColor: 'green',
      target: 'wechat-mp',
    });
  }
  if (summary.failed_attachments > 0) {
    tasks.push({
      key: 'attachment-failures',
      title: '附件归档失败',
      meta: `${summary.failed_attachments} 个附件需要重试归档或检查授权`,
      tag: '附件',
      tagColor: 'gold',
      target: 'jobs',
    });
  }
  reminderItems.slice(0, 3).forEach((item) => {
    tasks.push({
      key: `reminder-${item.id}`,
      title: displayText(item.tender?.title || item.note, '商机提醒'),
      meta: `${displayText(item.owner_user, '未分配')} · ${statusLabel(item.status)}`,
      tag: '提醒',
      tagColor: 'red',
      time: item.reminder_at ? dayjs(item.reminder_at).format('MM-DD HH:mm') : undefined,
      target: 'opportunities',
      targetOptions: { opportunityId: item.id },
    });
  });
  dueSoonItems.slice(0, 3).forEach((item) => {
    tasks.push({
      key: `deadline-${item.id}`,
      title: displayText(item.tender?.title || item.note, '即将截止商机'),
      meta: `${displayText(item.tender?.buyer_name || item.tender?.source_name, '未知客户')} · ${displayText(item.owner_user, '未分配')}`,
      tag: '截止',
      tagColor: 'orange',
      time: deadlineLabel(item.tender?.bid_deadline),
      target: 'opportunities',
      targetOptions: { opportunityId: item.id },
    });
  });
  abnormalSources.slice(0, 2).forEach((item) => {
    tasks.push({
      key: `source-${item.id}`,
      title: displayText(item.name, '未知数据源'),
      meta: displayText(item.last_run_error || item.notes, '数据源同步异常，需要检查'),
      tag: '数据源',
      tagColor: 'volcano',
      target: 'sources',
      targetOptions: { sourceFilter: 'abnormal', sourceId: item.id },
    });
  });
  jobs.filter(isJobDegraded).slice(0, 2).forEach((item) => {
    tasks.push({
      key: `job-${item.id}`,
      title: jobKindLabel(item.kind),
      meta: displayText(item.error, jobIssueMeta(item)),
      tag: '任务',
      tagColor: 'red',
      time: dayjs(item.updated_at).format('MM-DD HH:mm'),
      target: 'jobs',
    });
  });
  return tasks.slice(0, 6);
}

function buildBrandDynamics(tenders: Tender[]) {
  const groups = new Map<string, { name: string; count: number; latest?: string; region?: string }>();
  tenders.forEach((item) => {
    const name = displayText(item.buyer_name || item.source_name, '未知企业');
    const current = groups.get(name) || { name, count: 0, region: item.region_name };
    current.count += 1;
    if (!current.latest || dayjs(item.publish_time || item.created_at).isAfter(dayjs(current.latest))) {
      current.latest = item.publish_time || item.created_at;
      current.region = item.region_name || current.region;
    }
    groups.set(name, current);
  });
  return Array.from(groups.values()).sort((a, b) => b.count - a.count);
}

function displayText(value: unknown, fallback: string) {
  const text = typeof value === 'string' ? value.trim() : '';
  if (!text || isUnreadableText(text)) return fallback;
  return text;
}

function isUnreadableText(value: string) {
  return /\?{5,}/.test(value) || /�/.test(value);
}

function isActiveOpportunity(item: Opportunity) {
  return !item.is_ignored && !closedStatuses.includes(item.status);
}

function isDeadlineWithinDays(item: Opportunity, days: number) {
  const left = daysUntil(item.tender?.bid_deadline);
  return left >= 0 && left <= days;
}

function daysUntil(value?: string) {
  if (!value) return Number.POSITIVE_INFINITY;
  return dayjs(value).startOf('day').diff(dayjs().startOf('day'), 'day');
}

function deadlineLabel(value?: string) {
  if (!value) return '未设置';
  const left = daysUntil(value);
  if (left < 0) return '已截止';
  if (left === 0) return '今天';
  if (left === 1) return '明天';
  return `${left} 天`;
}

function statusLabel(value: OpportunityStatus) {
  return flowColumns.find((item) => item.status === value)?.label || closedStatusLabels[value] || value;
}

function latestJobStatusColor(job?: Job) {
  if (!job) return 'default';
  if (job.status === 'success' && !isJobDegraded(job)) return 'green';
  if (job.status === 'running' || job.status === 'pending') return 'processing';
  if (job.status === 'partial_failed') return 'orange';
  return 'red';
}

function latestJobStatusLabel(job: Job) {
  if (job.status === 'success' && getJobFailureCount(job) > 0) {
    return `有 ${getJobFailureCount(job)} 项失败`;
  }
  return jobStatusLabel(job.status);
}

function jobStatusLabel(value: Job['status']) {
  if (value === 'success') return '成功';
  if (value === 'running') return '运行中';
  if (value === 'pending') return '等待中';
  if (value === 'partial_failed') return '部分失败';
  return '失败';
}

function jobIssueMeta(job: Job) {
  const failureCount = getJobFailureCount(job);
  if (failureCount > 0) {
    return `${failureCount} 个子项失败，建议进入任务中心查看详情`;
  }
  return '任务执行未完全成功';
}

function jobKindLabel(value: Job['kind']) {
  if (value === 'collector') return '公告采集任务';
  if (value === 'wechat_mp') return '公众号同步任务';
  if (value === 'attachment_archive') return '附件归档任务';
  if (value === 'retention_archive') return '公告归档任务';
  if (value === 'opensearch_reindex') return '搜索重建任务';
  if (value === 'opportunity_deadline_reminder') return '截止提醒任务';
  return value;
}
