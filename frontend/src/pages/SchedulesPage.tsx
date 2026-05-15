import { useEffect, useMemo, useState } from 'react';
import {
  ClockCircleOutlined,
  DeleteOutlined,
  EditOutlined,
  HistoryOutlined,
  PauseCircleOutlined,
  PlayCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  SyncOutlined,
} from '@ant-design/icons';
import {
  Button,
  Drawer,
  Form,
  Grid,
  Input,
  InputNumber,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  Tooltip,
  Typography,
  message,
} from 'antd';
import dayjs from 'dayjs';
import {
  createDefaultSchedules,
  createSchedule,
  deleteSchedule,
  getScheduleSummary,
  getSchedulerWorkerStatus,
  listScheduleLogs,
  listSchedules,
  runScheduleNow,
  runSchedulerTick,
  updateSchedule,
} from '../api/client';
import type { JobKind, JobStatus, ScheduledTask, ScheduledTaskCreate, ScheduledTaskRunLog, ScheduleSummary, SchedulerWorkerStatus, ScheduleType } from '../types';

type FormValues = {
  name: string;
  kind: JobKind;
  source?: string;
  pages: number;
  limit: number;
  status: 'active' | 'paused';
  schedule_type: ScheduleType;
  daily_time?: string;
  interval_minutes?: number;
  timezone: string;
  max_retries: number;
  params_text?: string;
};

const kindOptions: Array<{ value: JobKind; label: string }> = [
  { value: 'collector', label: '数据源同步' },
  { value: 'wechat_mp', label: '微信公众号同步' },
  { value: 'attachment_archive', label: '附件归档' },
  { value: 'source_url_review', label: '源链接浏览器复核' },
  { value: 'opensearch_reindex', label: 'OpenSearch 重建索引' },
  { value: 'retention_archive', label: '数据保留归档' },
];

const hiddenScheduleKinds = new Set<JobKind>(['data_quality_review']);

const defaultSourceReviewParams = {
  render_js: true,
  status: 'needs_render',
  review_status: 'pending',
};

const sourceOptions = [
  { value: 'public', label: '公开源' },
  { value: 'commercial_visible', label: '商业可见' },
  { value: 'ccgp', label: '中国政府采购网' },
  { value: 'ggzy', label: '全国公共资源交易平台' },
  { value: 'cebpub', label: '中国招标投标公共服务平台' },
  { value: 'zycg', label: '中央政府采购网' },
  { value: 'zjggzy', label: '浙江公共资源交易' },
  { value: 'jscgp', label: '江苏政府采购网' },
  { value: 'shggzy', label: '上海公共资源交易' },
  { value: 'gdggzy', label: '广东公共资源交易' },
  { value: 'jsggzy', label: '江苏公共资源交易' },
  { value: 'cmcc', label: '中国移动采购与招标网' },
  { value: 'sgcc', label: '国家电网电子商务平台' },
  { value: 'cntcitc', label: '中招国际招标' },
  { value: 'ibrief', label: '有单 iBrief' },
  { value: 'yfbzb', label: '乙方宝游客页' },
];

const statusMeta: Record<string, { color: string; label: string }> = {
  active: { color: 'green', label: '启用' },
  paused: { color: 'default', label: '暂停' },
  pending: { color: 'default', label: '等待中' },
  running: { color: 'processing', label: '运行中' },
  success: { color: 'green', label: '成功' },
  partial_failed: { color: 'orange', label: '部分失败' },
  failed: { color: 'red', label: '失败' },
};

const emptySummary: ScheduleSummary = {
  total: 0,
  active: 0,
  paused: 0,
  due_now: 0,
  running: 0,
  failed: 0,
  recent_total: 0,
  recent_success: 0,
  recent_failed: 0,
  recent_success_rate: 100,
};

export default function SchedulesPage() {
  const [form] = Form.useForm<FormValues>();
  const [items, setItems] = useState<ScheduledTask[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editing, setEditing] = useState<ScheduledTask | null>(null);
  const [runningId, setRunningId] = useState('');
  const [ticking, setTicking] = useState(false);
  const [creatingDefaults, setCreatingDefaults] = useState(false);
  const [logOpen, setLogOpen] = useState(false);
  const [logLoading, setLogLoading] = useState(false);
  const [selectedTask, setSelectedTask] = useState<ScheduledTask | null>(null);
  const [logs, setLogs] = useState<ScheduledTaskRunLog[]>([]);
  const [workerStatus, setWorkerStatus] = useState<SchedulerWorkerStatus | null>(null);
  const [summary, setSummary] = useState<ScheduleSummary>(emptySummary);

  const visibleItems = useMemo(() => items.filter((item) => !hiddenScheduleKinds.has(item.kind)), [items]);
  const activeCount = summary.active || visibleItems.filter((item) => item.status === 'active').length;
  const failedCount = summary.failed || visibleItems.filter((item) => item.last_status === 'failed').length;
  const watchedKind = Form.useWatch('kind', form);
  const watchedScheduleType = Form.useWatch('schedule_type', form);
  const screens = Grid.useBreakpoint();
  const showWideScheduleColumns = Boolean(screens.xxl);

  const fetchData = async () => {
    setLoading(true);
    try {
      const [scheduleResult, statusResult, summaryResult] = await Promise.all([
        listSchedules(),
        getSchedulerWorkerStatus().catch(() => null),
        getScheduleSummary().catch(() => emptySummary),
      ]);
      setItems(scheduleResult.items);
      setWorkerStatus(statusResult);
      setSummary(summaryResult);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载调度配置失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const openCreate = () => {
    setEditing(null);
    form.setFieldsValue({
      name: '',
      kind: 'collector',
      source: 'public',
      pages: 1,
      limit: 20,
      status: 'active',
      schedule_type: 'daily',
      daily_time: '07:30',
      interval_minutes: undefined,
      timezone: 'Asia/Shanghai',
      max_retries: 1,
      params_text: '{}',
    });
    setDrawerOpen(true);
  };

  const openEdit = (task: ScheduledTask) => {
    setEditing(task);
    form.setFieldsValue({
      name: task.name,
      kind: task.kind,
      source: task.source,
      pages: task.pages,
      limit: task.limit,
      status: task.status,
      schedule_type: task.schedule_type,
      daily_time: task.daily_time,
      interval_minutes: task.interval_minutes,
      timezone: task.timezone,
      max_retries: task.max_retries,
      params_text: JSON.stringify(task.params || {}, null, 2),
    });
    setDrawerOpen(true);
  };

  const submit = async () => {
    const values = await form.validateFields();
    setSaving(true);
    try {
      const payload = toPayload(values);
      if (editing) {
        await updateSchedule(editing.id, payload);
        message.success('调度配置已更新');
      } else {
        await createSchedule(payload);
        message.success('调度配置已创建');
      }
      setDrawerOpen(false);
      fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '保存调度配置失败');
    } finally {
      setSaving(false);
    }
  };

  const toggleStatus = async (task: ScheduledTask) => {
    const nextStatus = task.status === 'active' ? 'paused' : 'active';
    try {
      await updateSchedule(task.id, { status: nextStatus });
      message.success(nextStatus === 'active' ? '调度已启用' : '调度已暂停');
      fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '更新调度状态失败');
    }
  };

  const runNow = async (task: ScheduledTask) => {
    setRunningId(task.id);
    try {
      await runScheduleNow(task.id);
      message.success('已创建立即执行任务');
      fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '创建立即执行任务失败');
    } finally {
      setRunningId('');
    }
  };

  const deleteItem = async (task: ScheduledTask) => {
    try {
      await deleteSchedule(task.id);
      message.success('调度配置已删除');
      fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '删除调度配置失败');
    }
  };

  const tickOnce = async () => {
    setTicking(true);
    try {
      const result = await runSchedulerTick();
      message.success(`调度扫描完成：创建 ${result.created_jobs.length} 个，重试 ${result.retried_jobs.length} 个`);
      fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '调度扫描失败');
    } finally {
      setTicking(false);
    }
  };

  const createDefaults = async () => {
    setCreatingDefaults(true);
    try {
      const result = await createDefaultSchedules();
      message.success(`默认模板已处理：新增 ${result.created.length} 个，已存在 ${result.skipped.length} 个`);
      fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '创建默认调度模板失败');
    } finally {
      setCreatingDefaults(false);
    }
  };

  const openLogs = async (task: ScheduledTask) => {
    setSelectedTask(task);
    setLogOpen(true);
    setLogLoading(true);
    try {
      setLogs((await listScheduleLogs(task.id)).items);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载调度运行历史失败');
    } finally {
      setLogLoading(false);
    }
  };

  return (
    <Space direction="vertical" size={16} className="page-stack schedules-page">
      <div className="toolbar jobs-toolbar">
        <Space direction="vertical" size={2}>
          <Typography.Text strong>调度配置</Typography.Text>
          <Typography.Text type="secondary">每天自动同步、附件归档、索引重建都在这里配置。</Typography.Text>
        </Space>
        <Space wrap>
          <Tag color="green">启用 {activeCount}</Tag>
          <Tag color={failedCount ? 'red' : 'default'}>失败 {failedCount}</Tag>
          <Tag color={summary.due_now ? 'orange' : 'default'}>待执行 {summary.due_now}</Tag>
          <Tag color={summary.recent_failed ? 'red' : 'green'}>24h成功率 {Math.round(summary.recent_success_rate ?? 100)}%</Tag>
          {summary.next_run_at ? <Tag>下次 {dayjs(summary.next_run_at).format('MM-DD HH:mm')}</Tag> : null}
          {workerStatus ? (
            <Tooltip title={workerStatusTooltip(workerStatus)}>
              <Tag color={workerStatusColor(workerStatus.status)}>{workerStatusLabel(workerStatus)}</Tag>
            </Tooltip>
          ) : null}
          <Button icon={<SyncOutlined />} onClick={tickOnce} loading={ticking}>
            扫描一次
          </Button>
          <Button icon={<ClockCircleOutlined />} onClick={createDefaults} loading={creatingDefaults}>
            默认模板
          </Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
            新增调度
          </Button>
          <Button icon={<ReloadOutlined />} onClick={fetchData} loading={loading} />
        </Space>
      </div>

      <Table
        className="schedule-table"
        rowKey="id"
        loading={loading}
        dataSource={visibleItems}
        tableLayout="fixed"
        pagination={{ showSizeChanger: false }}
        columns={[
          {
            title: '名称',
            dataIndex: 'name',
            width: screens.md ? 220 : 178,
            render: (value: string, record: ScheduledTask) => (
              <Space direction="vertical" size={0}>
                <Button type="link" className="table-title-link" onClick={() => openEdit(record)}>
                  {value}
                </Button>
                <Typography.Text type="secondary">{kindLabel(record.kind, record.source)}</Typography.Text>
                {record.last_status ? (
                  <Space size={4} wrap className="schedule-runtime-line">
                    <Tag color={statusMeta[record.last_status].color}>最近 {statusMeta[record.last_status].label}</Tag>
                    {record.last_error ? (
                      <Tooltip title={record.last_error}>
                        <Typography.Text type="danger" className="schedule-runtime-error">
                          {clipped(record.last_error)}
                        </Typography.Text>
                      </Tooltip>
                    ) : null}
                  </Space>
                ) : null}
              </Space>
            ),
          },
          {
            title: '状态',
            dataIndex: 'status',
            width: 90,
            responsive: ['sm'],
            render: (value: string) => <Tag color={statusMeta[value].color}>{statusMeta[value].label}</Tag>,
          },
          { title: '计划', width: 170, responsive: ['md'], render: (_: unknown, record: ScheduledTask) => scheduleText(record) },
          {
            title: '下次执行',
            dataIndex: 'next_run_at',
            width: 170,
            responsive: ['lg'],
            render: (value?: string) => (value ? dayjs(value).format('YYYY-MM-DD HH:mm') : '-'),
          },
          {
            title: '最近执行',
            dataIndex: 'last_run_at',
            width: 170,
            responsive: ['xl'],
            render: (value?: string) => (value ? dayjs(value).format('YYYY-MM-DD HH:mm') : '-'),
          },
          {
            title: '最近结果',
            dataIndex: 'last_status',
            width: 110,
            responsive: showWideScheduleColumns ? undefined : ['xxl'],
            render: (value?: JobStatus) => (value ? <Tag color={statusMeta[value].color}>{statusMeta[value].label}</Tag> : '-'),
          },
          {
            title: '重试',
            width: 90,
            responsive: showWideScheduleColumns ? undefined : ['xxl'],
            render: (_: unknown, record: ScheduledTask) => `${record.retry_count}/${record.max_retries}`,
          },
          {
            title: '最近错误',
            dataIndex: 'last_error',
            width: 240,
            responsive: showWideScheduleColumns ? undefined : ['xxl'],
            render: (value?: string) =>
              value ? (
                <Tooltip title={value}>
                  <Typography.Text type="danger">{clipped(value)}</Typography.Text>
                </Tooltip>
              ) : (
                <Typography.Text type="secondary">-</Typography.Text>
              ),
          },
          {
            title: '操作',
            width: screens.md ? 236 : 132,
            render: (_: unknown, record: ScheduledTask) => (
              <Space className="schedule-actions" size={6} wrap>
                <Tooltip title="编辑">
                  <Button size="small" aria-label="编辑" icon={<EditOutlined />} onClick={() => openEdit(record)} />
                </Tooltip>
                <Tooltip title={record.status === 'active' ? '暂停' : '启用'}>
                  <Button
                    size="small"
                    aria-label={record.status === 'active' ? '暂停' : '启用'}
                    icon={record.status === 'active' ? <PauseCircleOutlined /> : <PlayCircleOutlined />}
                    onClick={() => toggleStatus(record)}
                  />
                </Tooltip>
                <Tooltip title="运行">
                  <Button
                    size="small"
                    aria-label="运行"
                    icon={<ClockCircleOutlined />}
                    loading={runningId === record.id}
                    onClick={() => runNow(record)}
                  />
                </Tooltip>
                <Tooltip title="历史">
                  <Button size="small" aria-label="历史" icon={<HistoryOutlined />} onClick={() => openLogs(record)} />
                </Tooltip>
                <Popconfirm title="删除这个调度配置？" onConfirm={() => deleteItem(record)}>
                  <Button size="small" danger aria-label="删除" icon={<DeleteOutlined />} />
                </Popconfirm>
              </Space>
            ),
          },
        ]}
      />

      <Drawer
        title={`${selectedTask?.name || '调度'} 运行历史`}
        width={780}
        open={logOpen}
        onClose={() => setLogOpen(false)}
      >
        <Table
          rowKey="id"
          size="small"
          loading={logLoading}
          dataSource={logs}
          pagination={false}
          columns={[
            {
              title: '触发时间',
              dataIndex: 'created_at',
              width: 160,
              render: (value: string) => dayjs(value).format('YYYY-MM-DD HH:mm:ss'),
            },
            {
              title: '原因',
              dataIndex: 'trigger_reason',
              width: 100,
              render: triggerReasonLabel,
            },
            {
              title: 'Job',
              dataIndex: 'job_id',
              width: 120,
              render: (value: string) => (
                <Typography.Text copyable={{ text: value }} className="job-id-short">
                  {value.slice(0, 8)}
                </Typography.Text>
              ),
            },
            {
              title: '状态',
              dataIndex: 'job_status',
              width: 110,
              render: (value: JobStatus) => <Tag color={statusMeta[value].color}>{statusMeta[value].label}</Tag>,
            },
            {
              title: '耗时',
              dataIndex: 'duration_seconds',
              width: 90,
              render: (value?: number) => (value === undefined || value === null ? '-' : formatDuration(value)),
            },
            {
              title: '结果摘要',
              dataIndex: 'result_summary',
              width: 180,
              render: (value: Record<string, number>) => summaryTags(value),
            },
            {
              title: '错误',
              dataIndex: 'error_message',
              render: (value?: string) => (
                <Typography.Text type={value ? 'danger' : 'secondary'}>{value ? clipped(value) : '-'}</Typography.Text>
              ),
            },
          ]}
        />
      </Drawer>

      <Drawer
        title={editing ? '编辑调度' : '新增调度'}
        width={560}
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        extra={
          <Button type="primary" onClick={submit} loading={saving}>
            保存
          </Button>
        }
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="名称" rules={[{ required: true }]}>
            <Input placeholder="例如：每天同步公开源" />
          </Form.Item>
          <Form.Item name="kind" label="任务类型" rules={[{ required: true }]}>
            <Select options={kindOptions} />
          </Form.Item>
          {watchedKind === 'collector' ? (
            <Form.Item name="source" label="同步范围" rules={[{ required: true }]}>
              <Select options={sourceOptions} />
            </Form.Item>
          ) : null}
          <Space.Compact block>
            <Form.Item name="pages" label="页数" className="schedule-compact-field">
              <InputNumber min={1} max={5} style={{ width: '100%' }} />
            </Form.Item>
            <Form.Item name="limit" label="每页数量/批量" className="schedule-compact-field">
              <InputNumber min={1} max={100} style={{ width: '100%' }} />
            </Form.Item>
          </Space.Compact>
          <Form.Item name="schedule_type" label="调度方式" rules={[{ required: true }]}>
            <Select
              options={[
                { value: 'daily', label: '每天固定时间' },
                { value: 'interval', label: '每隔 N 分钟' },
              ]}
            />
          </Form.Item>
          {watchedScheduleType === 'daily' ? (
            <Form.Item
              name="daily_time"
              label="每天执行时间"
              rules={[{ required: true, pattern: /^([01]\d|2[0-3]):[0-5]\d$/, message: '请使用 HH:mm' }]}
            >
              <Input placeholder="07:30" />
            </Form.Item>
          ) : (
            <Form.Item name="interval_minutes" label="间隔分钟" rules={[{ required: true }]}>
              <InputNumber min={1} max={1440} style={{ width: '100%' }} />
            </Form.Item>
          )}
          <Form.Item name="timezone" label="时区" rules={[{ required: true }]}>
            <Input placeholder="Asia/Shanghai" />
          </Form.Item>
          <Form.Item name="max_retries" label="失败自动重试次数">
            <InputNumber min={0} max={5} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select
              options={[
                { value: 'active', label: '启用' },
                { value: 'paused', label: '暂停' },
              ]}
            />
          </Form.Item>
          <Form.Item name="params_text" label="高级参数 JSON">
            <Input.TextArea
              rows={5}
              placeholder={
                watchedKind === 'source_url_review'
                  ? JSON.stringify(defaultSourceReviewParams, null, 2)
                  : '{"api_base_url":"https://example.com/api/v1"}'
              }
            />
          </Form.Item>
        </Form>
      </Drawer>
    </Space>
  );
}

function toPayload(values: FormValues): ScheduledTaskCreate {
  let params: Record<string, unknown> = {};
  const paramsText = values.params_text?.trim();
  if (paramsText) {
    params = JSON.parse(paramsText) as Record<string, unknown>;
  }
  if (values.kind === 'source_url_review' && !Object.keys(params).length) {
    params = defaultSourceReviewParams;
  }
  return {
    name: values.name,
    kind: values.kind,
    source: values.kind === 'collector' ? values.source : undefined,
    pages: values.pages,
    limit: values.limit,
    params,
    status: values.status,
    schedule_type: values.schedule_type,
    daily_time: values.schedule_type === 'daily' ? values.daily_time : undefined,
    interval_minutes: values.schedule_type === 'interval' ? values.interval_minutes : undefined,
    timezone: values.timezone,
    max_retries: values.max_retries,
  };
}

function kindLabel(kind: JobKind, source?: string) {
  if (kind === 'source_url_review') return '源链接浏览器复核';
  if (kind === 'data_quality_review') return '同步后质量检查';
  if (kind === 'retention_archive') return '数据保留归档';
  if (kind === 'collector') {
    return `数据源同步 / ${source || '-'}`;
  }
  if (kind === 'wechat_mp') return '微信公众号同步';
  if (kind === 'attachment_archive') return '附件归档';
  return 'OpenSearch 重建索引';
}

function triggerReasonLabel(value: string) {
  if (value === 'manual') return <Tag color="blue">手动</Tag>;
  if (value === 'retry') return <Tag color="orange">重试</Tag>;
  if (value === 'schedule') return <Tag color="green">定时</Tag>;
  return <Tag>{value}</Tag>;
}

function scheduleText(task: ScheduledTask) {
  if (task.schedule_type === 'interval') {
    return `每 ${task.interval_minutes || '-'} 分钟`;
  }
  return `每天 ${task.daily_time || '-'} ${task.timezone}`;
}

function clipped(value: string) {
  return value.length > 100 ? `${value.slice(0, 100)}...` : value;
}

function formatDuration(value: number) {
  if (value < 60) return `${Math.round(value)}s`;
  return `${Math.floor(value / 60)}m ${Math.round(value % 60)}s`;
}

function summaryTags(value: Record<string, number>) {
  const entries = Object.entries(value || {}).filter(([, count]) => count !== undefined && count !== null);
  if (!entries.length) {
    return <Typography.Text type="secondary">-</Typography.Text>;
  }
  return (
    <Space size={4} wrap>
      {entries.slice(0, 3).map(([key, count]) => (
        <Tag key={key}>{resultSummaryLabel(key)} {count}</Tag>
      ))}
    </Space>
  );
}

function resultSummaryLabel(key: string) {
  const labels: Record<string, string> = {
    total: '总数',
    total_fetched: '抓取',
    total_ingested: '入库',
    ingested: '入库',
    duplicates: '重复',
    failed: '失败',
    updated: '更新',
    archived: '归档',
    indexed: '索引',
    scanned: '扫描',
    valid: '通过',
    needs_render: '待渲染',
    needs_review: '待人工',
    invalid_source_url: '无效',
    items: '明细',
  };
  return labels[key] || key;
}

function workerStatusColor(status: SchedulerWorkerStatus['status']) {
  if (status === 'ok') return 'green';
  if (status === 'failed') return 'red';
  if (status === 'stale') return 'orange';
  return 'default';
}

function workerStatusLabel(status: SchedulerWorkerStatus) {
  if (status.status === 'ok') return '调度服务正常';
  if (status.status === 'failed') return '调度服务失败';
  if (status.status === 'stale') return '调度服务未上报';
  return '调度服务未知';
}

function workerStatusTooltip(status: SchedulerWorkerStatus) {
  const heartbeat = status.last_heartbeat_at ? dayjs(status.last_heartbeat_at).format('YYYY-MM-DD HH:mm:ss') : '无';
  const summary = `最近心跳：${heartbeat}，创建 ${status.last_tick_created}，重试 ${status.last_tick_retried}，刷新 ${status.last_tick_refreshed}`;
  return status.error_message ? `${status.message} ${summary}。错误：${status.error_message}` : `${status.message} ${summary}`;
}
