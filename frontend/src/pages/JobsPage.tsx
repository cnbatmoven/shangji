import { useEffect, useMemo, useState } from 'react';
import { CloudUploadOutlined, ReloadOutlined, RetweetOutlined } from '@ant-design/icons';
import { Button, Descriptions, Drawer, Empty, Space, Table, Tag, Typography, message } from 'antd';
import dayjs from 'dayjs';
import {
  createAttachmentArchiveJob,
  createRetentionArchiveJob,
  listJobs,
  retryJob,
} from '../api/client';
import type { CollectorRunResponse, Job, JobStatus, WechatMpSyncResponse } from '../types';

const hiddenQualityJobKinds = new Set(['source_url_review', 'data_quality_review']);

const statusMeta: Record<JobStatus, { color: string; label: string }> = {
  pending: { color: 'default', label: '等待中' },
  running: { color: 'processing', label: '运行中' },
  success: { color: 'green', label: '成功' },
  partial_failed: { color: 'orange', label: '部分失败' },
  failed: { color: 'red', label: '失败' },
};

export default function JobsPage() {
  const [items, setItems] = useState<Job[]>([]);
  const [loading, setLoading] = useState(false);
  const [retryingId, setRetryingId] = useState('');
  const [archiveLoading, setArchiveLoading] = useState(false);
  const [retentionLoading, setRetentionLoading] = useState(false);
  const [selectedJob, setSelectedJob] = useState<Job | null>(null);

  const visibleItems = useMemo(() => items.filter((item) => !hiddenQualityJobKinds.has(item.kind)), [items]);
  const runningCount = useMemo(
    () => visibleItems.filter((item) => ['pending', 'running'].includes(item.status)).length,
    [visibleItems],
  );
  const failedCount = useMemo(
    () => visibleItems.filter((item) => ['failed', 'partial_failed'].includes(item.status)).length,
    [visibleItems],
  );

  const fetchData = async () => {
    setLoading(true);
    try {
      setItems((await listJobs(50)).items);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载任务失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
    const timer = window.setInterval(fetchData, 5000);
    return () => window.clearInterval(timer);
  }, []);

  const handleRetry = async (job: Job) => {
    setRetryingId(job.id);
    try {
      await retryJob(job.id);
      message.success('已创建重试任务');
      fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '重试失败');
    } finally {
      setRetryingId('');
    }
  };

  const createArchiveJob = async () => {
    setArchiveLoading(true);
    try {
      await createAttachmentArchiveJob(20);
      message.success('附件归档任务已创建');
      fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '创建附件归档任务失败');
    } finally {
      setArchiveLoading(false);
    }
  };

  const createRetentionJob = async () => {
    setRetentionLoading(true);
    try {
      await createRetentionArchiveJob(100);
      message.success('数据保留归档任务已创建');
      fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '创建数据保留归档任务失败');
    } finally {
      setRetentionLoading(false);
    }
  };

  return (
    <Space direction="vertical" size={16} className="page-stack jobs-page">
      <div className="toolbar jobs-toolbar">
        <Space direction="vertical" size={2}>
          <Typography.Text strong>任务中心</Typography.Text>
          <Typography.Text type="secondary">展示最近 50 个采集、公众号同步和附件归档任务。</Typography.Text>
        </Space>
        <Space>
          <Tag color="processing">运行 {runningCount}</Tag>
          <Tag color={failedCount ? 'red' : 'default'}>异常 {failedCount}</Tag>
          <Button icon={<CloudUploadOutlined />} onClick={createArchiveJob} loading={archiveLoading}>
            归档附件
          </Button>
          <Button icon={<CloudUploadOutlined />} onClick={createRetentionJob} loading={retentionLoading}>
            数据归档
          </Button>
          <Button icon={<ReloadOutlined />} onClick={fetchData} loading={loading} />
        </Space>
      </div>

      <Table
        rowKey="id"
        loading={loading}
        dataSource={visibleItems}
        locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
        columns={[
          {
            title: '任务',
            dataIndex: 'kind',
            width: 180,
            render: (_: string, record: Job) => (
              <Space direction="vertical" size={0}>
                <Button type="link" className="table-title-link" onClick={() => setSelectedJob(record)}>
                  {kindLabel(record)}
                </Button>
                <Typography.Text type="secondary" copyable={{ text: record.id }}>
                  {record.id.slice(0, 8)}
                </Typography.Text>
              </Space>
            ),
          },
          {
            title: '状态',
            dataIndex: 'status',
            width: 110,
            render: (value: JobStatus) => <Tag color={statusMeta[value].color}>{statusMeta[value].label}</Tag>,
          },
          { title: '范围', dataIndex: 'source', width: 150, render: (_: string, record: Job) => scopeLabel(record) },
          { title: '结果', width: 220, render: (_: unknown, record: Job) => resultSummary(record) },
          {
            title: '创建时间',
            dataIndex: 'created_at',
            width: 170,
            render: (value: string) => dayjs(value).format('YYYY-MM-DD HH:mm:ss'),
          },
          {
            title: '耗时',
            width: 100,
            render: (_: unknown, record: Job) => durationText(record),
          },
          {
            title: '操作',
            fixed: 'right' as const,
            width: 150,
            render: (_: unknown, record: Job) => (
              <Space>
                <Button size="small" onClick={() => setSelectedJob(record)}>
                  详情
                </Button>
                <Button
                  size="small"
                  icon={<RetweetOutlined />}
                  loading={retryingId === record.id}
                  disabled={['pending', 'running'].includes(record.status)}
                  onClick={() => handleRetry(record)}
                >
                  重试
                </Button>
              </Space>
            ),
          },
        ]}
      />

      <Drawer title="任务详情" width={760} open={!!selectedJob} onClose={() => setSelectedJob(null)}>
        {selectedJob ? (
          <Space direction="vertical" size={16} className="page-stack">
            <Descriptions bordered size="small" column={1}>
              <Descriptions.Item label="任务 ID">{selectedJob.id}</Descriptions.Item>
              <Descriptions.Item label="任务类型">{kindLabel(selectedJob)}</Descriptions.Item>
              <Descriptions.Item label="状态">
                <Tag color={statusMeta[selectedJob.status].color}>{statusMeta[selectedJob.status].label}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="参数">
                <pre className="job-json">{JSON.stringify(jobParams(selectedJob), null, 2)}</pre>
              </Descriptions.Item>
              <Descriptions.Item label="结果">
                <pre className="job-json">{JSON.stringify(selectedJob.result || {}, null, 2)}</pre>
              </Descriptions.Item>
              <Descriptions.Item label="错误">{selectedJob.error || '-'}</Descriptions.Item>
            </Descriptions>
          </Space>
        ) : null}
      </Drawer>
    </Space>
  );
}

function kindLabel(job: Job) {
  if (job.kind === 'data_quality_review' || job.kind === 'source_url_review') return '同步后质量检查';
  if (job.kind === 'retention_archive') return '数据保留归档';
  if (job.kind === 'collector') {
    if (job.source === 'public') return '同步公开源';
    if (job.source === 'commercial_visible') return '同步商业可见';
    return `同步 ${job.source || '数据源'}`;
  }
  if (job.kind === 'wechat_mp') return '微信公众号同步';
  if (job.kind === 'attachment_archive') return '附件归档';
  return 'OpenSearch 重建索引';
}

function scopeLabel(job: Job) {
  if (job.kind === 'data_quality_review') return `${job.limit} 条`;
  if (job.kind === 'source_url_review') return `${job.limit} 条`;
  if (job.kind === 'retention_archive') return `${job.limit} 条/批`;
  if (job.kind === 'collector') {
    return job.source || '-';
  }
  if (job.kind === 'wechat_mp') return '公众号配置';
  if (job.kind === 'attachment_archive') return `${job.limit} 个附件`;
  return '全部标讯';
}

function jobParams(job: Job) {
  return {
    kind: job.kind,
    source: job.source,
    pages: job.pages,
    limit: job.limit,
    params: job.params,
  };
}

function resultSummary(job: Job) {
  if (job.error) return <Typography.Text type="danger">{job.error.slice(0, 80)}</Typography.Text>;
  if (!job.result) return <Typography.Text type="secondary">-</Typography.Text>;
  if ('total_ingested' in job.result) {
    const result = job.result as CollectorRunResponse | WechatMpSyncResponse;
    const updated = 'total_updated' in result && result.total_updated ? ` / 更新 ${result.total_updated}` : '';
    const skipped = 'total_skipped' in result && result.total_skipped ? ` / 过滤 ${result.total_skipped}` : '';
    return `读取 ${'total_fetched' in result ? result.total_fetched : 0} / 新增 ${result.total_ingested}${updated}${skipped}`;
  }
  const archive = job.result as Record<string, number>;
  if ('archived_tenders' in archive) {
    return `归档 ${archive.archived_tenders || 0} / 清理日志 ${(archive.deleted_source_logs || 0) + (archive.deleted_schedule_logs || 0)}`;
  }
  if ('stored' in archive) return `归档 ${archive.stored || 0} / 跳过 ${archive.skipped || 0} / 失败 ${archive.failed || 0}`;
  if ('indexed' in archive) return `已索引 ${archive.indexed || 0}`;
  if ('scanned' in archive) {
    const explicitIssues = Number(archive.issues || 0);
    const issues =
      explicitIssues ||
      Number(archive.invalid_source_url || 0) + Number(archive.needs_review || 0) + Number(archive.needs_render || 0);
    return `扫描 ${archive.scanned || 0} / 异常 ${issues}`;
  }
  return '已完成';
}

function durationText(job: Job) {
  if (!job.started_at) return '-';
  const end = job.finished_at ? dayjs(job.finished_at) : dayjs();
  return `${Math.max(end.diff(dayjs(job.started_at), 'second'), 0)}s`;
}
