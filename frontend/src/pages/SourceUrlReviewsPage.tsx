import { useEffect, useMemo, useState } from 'react';
import {
  CheckCircleOutlined,
  EyeOutlined,
  LinkOutlined,
  ReloadOutlined,
  SearchOutlined,
  StopOutlined,
  SyncOutlined,
} from '@ant-design/icons';
import {
  Alert,
  Button,
  Descriptions,
  Drawer,
  Empty,
  Input,
  Segmented,
  Space,
  Table,
  Tag,
  Tooltip,
  Typography,
  message,
} from 'antd';
import dayjs from 'dayjs';
import {
  createJob,
  discoverOneSourceUrlReviewCandidate,
  getRendererHealth,
  listSourceUrlReviews,
  recheckSourceUrlReview,
  resolveSourceUrlReview,
  runSourceUrlReviews,
} from '../api/client';
import type {
  SourceUrlReview,
  SourceUrlReviewCandidate,
  SourceUrlReviewState,
  SourceUrlReviewStatus,
  RendererHealth,
} from '../types';

const statusOptions: Array<{ label: string; value: SourceUrlReviewStatus | '' }> = [
  { label: '全部状态', value: '' },
  { label: '需渲染', value: 'needs_render' },
  { label: '待复核', value: 'needs_review' },
  { label: '链接无效', value: 'invalid_source_url' },
  { label: '已确认', value: 'valid' },
];

const reviewStatusOptions: Array<{ label: string; value: SourceUrlReviewState | '' }> = [
  { label: '全部处理', value: '' },
  { label: '待处理', value: 'pending' },
  { label: '已解决', value: 'resolved' },
  { label: '已忽略', value: 'ignored' },
];

function statusTag(status: SourceUrlReviewStatus) {
  if (status === 'valid') return <Tag color="green">已确认</Tag>;
  if (status === 'needs_render') return <Tag color="blue">需渲染</Tag>;
  if (status === 'needs_review') return <Tag color="orange">待复核</Tag>;
  return <Tag color="red">链接无效</Tag>;
}

function reviewStatusTag(status: SourceUrlReviewState) {
  if (status === 'resolved') return <Tag color="green">已解决</Tag>;
  if (status === 'ignored') return <Tag>已忽略</Tag>;
  return <Tag color="gold">待处理</Tag>;
}

function candidateStatusTag(status: string) {
  if (status === 'accepted') return <Tag color="green">已校验</Tag>;
  if (status === 'rejected') return <Tag color="red">未通过</Tag>;
  if (status === 'error') return <Tag color="red">校验异常</Tag>;
  return <Tag>未校验</Tag>;
}

function evidenceText(value: unknown) {
  if (value === undefined || value === null || value === '') {
    return '-';
  }
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
    return String(value);
  }
  return JSON.stringify(value);
}

function candidatesFromEvidence(review: SourceUrlReview | null): SourceUrlReviewCandidate[] {
  const direct = review?.candidates || [];
  if (direct.length) {
    return direct;
  }
  const raw = review?.evidence?.source_url_candidates;
  if (!Array.isArray(raw)) {
    return [];
  }
  return raw
    .filter((item): item is Record<string, unknown> => Boolean(item && typeof item === 'object'))
    .map((item) => ({
      url: String(item.url || ''),
      final_url: typeof item.final_url === 'string' ? item.final_url : undefined,
      label: typeof item.label === 'string' ? item.label : undefined,
      score: Number(item.score || 0),
      validation_status: String(item.validation_status || 'unverified'),
      validation_error: typeof item.validation_error === 'string' ? item.validation_error : undefined,
      is_attachment: Boolean(item.is_attachment),
      evidence: item.evidence && typeof item.evidence === 'object' ? item.evidence as Record<string, unknown> : {},
    }))
    .filter((item) => item.url);
}

function candidateUrl(candidate: SourceUrlReviewCandidate) {
  return candidate.final_url || candidate.url;
}

function batchLimit(value: number) {
  return Math.max(1, Math.min(value || 20, 100));
}

export default function SourceUrlReviewsPage() {
  const [items, setItems] = useState<SourceUrlReview[]>([]);
  const [summary, setSummary] = useState<Record<string, number>>({});
  const [status, setStatus] = useState<SourceUrlReviewStatus | ''>('');
  const [reviewStatus, setReviewStatus] = useState<SourceUrlReviewState | ''>('pending');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [actingId, setActingId] = useState('');
  const [selected, setSelected] = useState<SourceUrlReview | null>(null);
  const [manualSourceUrl, setManualSourceUrl] = useState('');
  const [rendererHealth, setRendererHealth] = useState<RendererHealth | null>(null);

  const pendingCount = useMemo(
    () => (summary.needs_render || 0) + (summary.needs_review || 0) + (summary.invalid_source_url || 0),
    [summary],
  );
  const selectedCandidates = useMemo(() => candidatesFromEvidence(selected), [selected]);

  const fetchData = async () => {
    setLoading(true);
    try {
      const result = await listSourceUrlReviews({
        status: status || undefined,
        review_status: reviewStatus || undefined,
        page,
        page_size: pageSize,
      });
      setItems(result.items);
      setSummary(result.summary || {});
      setTotal(result.total || 0);
      setPage(result.page || page);
      setPageSize(result.page_size || pageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载源链接审核失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, [status, reviewStatus, page, pageSize]);

  useEffect(() => {
    getRendererHealth()
      .then(setRendererHealth)
      .catch(() => setRendererHealth(null));
  }, []);

  useEffect(() => {
    setManualSourceUrl(selected?.final_url || selected?.source_url || '');
  }, [selected]);

  const createReviewJob = async (
    label: string,
    params: Record<string, unknown>,
    fallbackLimit = pageSize,
  ) => {
    setRunning(true);
    try {
      const job = await createJob({
        kind: 'source_url_review',
        limit: batchLimit(fallbackLimit),
        pages: 1,
        params,
      });
      message.success(`${label}已进入任务中心：${job.id}`);
      await fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : `${label}失败`);
    } finally {
      setRunning(false);
    }
  };

  const queueRenderReviews = async () => {
    await createReviewJob('需渲染复核', {
      render_js: true,
      status: 'needs_render',
      review_status: 'pending',
    }, summary.needs_render || pageSize);
    setPage(1);
    setStatus('needs_render');
    setReviewStatus('pending');
  };

  const queueCandidateDiscovery = async (targetStatus: SourceUrlReviewStatus) => {
    await createReviewJob(
      targetStatus === 'invalid_source_url' ? '无效链接重新寻源' : '待复核候选寻源',
      {
        action: 'discover_candidates',
        status: targetStatus,
        review_status: 'pending',
      },
      targetStatus === 'invalid_source_url' ? summary.invalid_source_url || pageSize : summary.needs_review || pageSize,
    );
    setPage(1);
    setStatus(targetStatus);
    setReviewStatus('pending');
  };

  const runHttpScan = async () => {
    setRunning(true);
    try {
      const result = await runSourceUrlReviews({ limit: Math.max(1, Math.min(pageSize, 500)), render_js: false });
      message.success(`静态复核完成：扫描 ${result.scanned} 条`);
      await fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '静态复核失败');
    } finally {
      setRunning(false);
    }
  };

  const recheckOne = async (record: SourceUrlReview, renderJs: boolean) => {
    setActingId(record.id);
    try {
      await recheckSourceUrlReview(record.id, renderJs);
      message.success(renderJs ? '浏览器复检完成' : '静态复检完成');
      await fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '复检失败');
    } finally {
      setActingId('');
    }
  };

  const discoverOne = async (record: SourceUrlReview) => {
    setActingId(record.id);
    try {
      const updated = await discoverOneSourceUrlReviewCandidate(record.id);
      message.success(`已找到 ${candidatesFromEvidence(updated).length} 个候选`);
      setSelected(updated);
      await fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '重新寻源失败');
    } finally {
      setActingId('');
    }
  };

  const resolveOne = async (
    record: SourceUrlReview,
    nextStatus: SourceUrlReviewState,
    options: { manual_source_url?: string; apply_final_url?: boolean; note?: string } = {},
  ) => {
    setActingId(record.id);
    try {
      await resolveSourceUrlReview(record.id, {
        review_status: nextStatus,
        resolved_by: '数据运营',
        note:
          options.note ||
          (options.manual_source_url || options.apply_final_url
            ? '人工确认并写回真实原公告详情页'
            : nextStatus === 'ignored'
              ? '人工忽略'
              : '人工确认'),
        ...options,
      });
      message.success(nextStatus === 'ignored' ? '已忽略' : '已确认');
      setSelected(null);
      await fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '更新处理状态失败');
    } finally {
      setActingId('');
    }
  };

  return (
    <Space direction="vertical" size={16} className="page-stack source-review-page" data-testid="source-review-page">
      <Alert
        type="info"
        showIcon
        message="源链接处理台"
        description="需渲染进入浏览器复核队列；待复核和链接无效进入候选寻源队列；人工选择候选后才会写回为已确认公告。"
      />
      {rendererHealth && !rendererHealth.enabled ? (
        <Alert
          type="warning"
          showIcon
          message="浏览器渲染运行时未启用"
          description="需渲染公告可以先入队留痕，但当前后端不会真正打开 JS 渲染页面；启用渲染运行时后再处理这批队列。"
        />
      ) : null}

      <div className="toolbar source-review-toolbar">
        <Space direction="vertical" size={2}>
          <Typography.Text strong>源公告链接审核</Typography.Text>
          <Typography.Text type="secondary">
            把未确认数据转成可处理队列，默认商机库只接收已确认详情页。
          </Typography.Text>
        </Space>
        <Space wrap>
          <Tag color={pendingCount ? 'orange' : 'green'}>待处理 {pendingCount}</Tag>
          <Tag color="blue">需渲染 {summary.needs_render || 0}</Tag>
          <Tag color="orange">待复核 {summary.needs_review || 0}</Tag>
          <Tag color="red">无效 {summary.invalid_source_url || 0}</Tag>
          <Button icon={<ReloadOutlined />} onClick={fetchData} loading={loading}>
            刷新
          </Button>
        </Space>
      </div>

      <Space wrap className="source-review-batch-actions">
        <Button
          type="primary"
          icon={<SyncOutlined />}
          onClick={queueRenderReviews}
          loading={running}
          data-testid="queue-render-reviews"
        >
          需渲染入队
        </Button>
        <Button
          icon={<SearchOutlined />}
          onClick={() => queueCandidateDiscovery('needs_review')}
          loading={running}
          data-testid="queue-needs-review-discovery"
        >
          待复核寻源
        </Button>
        <Button
          icon={<SearchOutlined />}
          onClick={() => queueCandidateDiscovery('invalid_source_url')}
          loading={running}
          data-testid="queue-invalid-link-discovery"
        >
          无效链接寻源
        </Button>
        <Button icon={<SyncOutlined />} onClick={runHttpScan} loading={running}>
          静态复核一批
        </Button>
      </Space>

      <div className="filter-bar source-review-filters">
        <Segmented
          value={status}
          options={statusOptions}
          onChange={(value) => {
            setPage(1);
            setStatus(value as SourceUrlReviewStatus | '');
          }}
        />
        <Segmented
          value={reviewStatus}
          options={reviewStatusOptions}
          onChange={(value) => {
            setPage(1);
            setReviewStatus(value as SourceUrlReviewState | '');
          }}
        />
        <Space size={8}>
          <Typography.Text type="secondary">数量</Typography.Text>
          <Typography.Text type="secondary">共 {total} 条</Typography.Text>
        </Space>
      </div>

      <Table
        data-testid="source-review-table"
        className="source-review-table"
        rowKey="id"
        loading={loading}
        dataSource={items}
        tableLayout="fixed"
        scroll={{ x: 1280 }}
        pagination={{
          current: page,
          pageSize,
          total,
          size: 'small',
          showSizeChanger: true,
          pageSizeOptions: ['10', '20', '50', '100'],
          showTotal: (value) => `共 ${value} 条`,
        }}
        onChange={(pagination) => {
          setPage(pagination.current || 1);
          setPageSize(pagination.pageSize || pageSize);
        }}
        locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
        columns={[
          {
            title: '状态',
            dataIndex: 'status',
            width: 105,
            render: (value: SourceUrlReviewStatus, record) => (
              <Space direction="vertical" size={2}>
                {statusTag(value)}
                {reviewStatusTag(record.review_status)}
              </Space>
            ),
          },
          {
            title: '公告',
            dataIndex: 'tender_title',
            width: 330,
            render: (value: string, record) => (
              <Space direction="vertical" size={2} className="source-review-title-cell">
                <Typography.Text strong ellipsis={{ tooltip: value }}>
                  {value}
                </Typography.Text>
                <Typography.Text type="secondary" ellipsis={{ tooltip: record.source_name }}>
                  {record.source_name}
                </Typography.Text>
              </Space>
            ),
          },
          {
            title: '源链接',
            dataIndex: 'source_url',
            width: 190,
            render: (value: string) => (
              <Typography.Text ellipsis={{ tooltip: value }}>
                <Typography.Link href={value} target="_blank" rel="noreferrer">
                  打开原链
                </Typography.Link>
              </Typography.Text>
            ),
          },
          {
            title: '候选',
            key: 'candidates',
            width: 105,
            render: (_, record) => {
              const count = candidatesFromEvidence(record).length;
              return count ? <Tag color="green">{count} 个候选</Tag> : <Tag>暂无</Tag>;
            },
          },
          {
            title: '证据',
            dataIndex: 'reason',
            width: 300,
            render: (value: string | undefined, record) => (
              <Space direction="vertical" size={2} className="source-review-evidence-cell">
                <Typography.Text ellipsis={{ tooltip: value }}>{value || '-'}</Typography.Text>
                <Typography.Text type="secondary">
                  标题 {evidenceText(record.evidence?.title_match_score)} / 正文 {evidenceText(record.evidence?.content_length)}
                </Typography.Text>
              </Space>
            ),
          },
          {
            title: '检查',
            dataIndex: 'checked_at',
            width: 135,
            render: (value: string, record) => (
              <Space direction="vertical" size={2}>
                <Typography.Text>{value ? dayjs(value).format('MM-DD HH:mm') : '-'}</Typography.Text>
                <Typography.Text type="secondary">{record.checked_count} 次</Typography.Text>
              </Space>
            ),
          },
          {
            title: '操作',
            key: 'actions',
            width: 290,
            render: (_, record) => (
              <Space size={6} wrap>
                <Tooltip title="查看证据和候选">
                  <Button size="small" aria-label="查看证据" icon={<EyeOutlined />} onClick={() => setSelected(record)} />
                </Tooltip>
                <Tooltip title="重新寻源">
                  <Button
                    size="small"
                    icon={<SearchOutlined />}
                    loading={actingId === record.id}
                    disabled={record.status === 'valid'}
                    onClick={() => discoverOne(record)}
                  />
                </Tooltip>
                <Tooltip title="静态复检">
                  <Button
                    size="small"
                    icon={<ReloadOutlined />}
                    loading={actingId === record.id}
                    onClick={() => recheckOne(record, false)}
                  />
                </Tooltip>
                <Tooltip title="浏览器复检">
                  <Button
                    size="small"
                    icon={<SyncOutlined />}
                    loading={actingId === record.id}
                    onClick={() => recheckOne(record, true)}
                  />
                </Tooltip>
                <Tooltip title="忽略">
                  <Button
                    size="small"
                    icon={<StopOutlined />}
                    disabled={record.review_status === 'ignored'}
                    loading={actingId === record.id}
                    onClick={() => resolveOne(record, 'ignored')}
                  />
                </Tooltip>
              </Space>
            ),
          },
        ]}
      />

      <Drawer
        title="源链接证据"
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        width={720}
        destroyOnClose
      >
        {selected && (
          <Space direction="vertical" size={16} className="source-review-drawer">
            <Descriptions column={1} size="small" bordered>
              <Descriptions.Item label="公告标题">{selected.tender_title}</Descriptions.Item>
              <Descriptions.Item label="来源">{selected.source_name}</Descriptions.Item>
              <Descriptions.Item label="状态">
                {statusTag(selected.status)} {reviewStatusTag(selected.review_status)}
              </Descriptions.Item>
              <Descriptions.Item label="原因">{selected.reason || '-'}</Descriptions.Item>
              <Descriptions.Item label="源链接">
                <Typography.Link href={selected.source_url} target="_blank" rel="noreferrer">
                  <LinkOutlined /> {selected.source_url}
                </Typography.Link>
              </Descriptions.Item>
              <Descriptions.Item label="最终链接">
                {selected.final_url ? (
                  <Typography.Link href={selected.final_url} target="_blank" rel="noreferrer">
                    <LinkOutlined /> {selected.final_url}
                  </Typography.Link>
                ) : (
                  '-'
                )}
              </Descriptions.Item>
            </Descriptions>

            <Space direction="vertical" size={8} className="source-review-candidate-box">
              <Space align="center" className="source-review-section-heading">
                <Typography.Text strong>候选源公告</Typography.Text>
                <Button
                  size="small"
                  icon={<SearchOutlined />}
                  loading={actingId === selected.id}
                  onClick={() => discoverOne(selected)}
                >
                  重新寻源
                </Button>
              </Space>
              {selectedCandidates.length ? (
                <Space direction="vertical" size={8} className="source-review-candidate-list">
                  {selectedCandidates.map((candidate, index) => (
                    <div className="source-review-candidate-row" key={`${candidate.url}-${index}`}>
                      <Space direction="vertical" size={4}>
                        <Space wrap>
                          {candidateStatusTag(candidate.validation_status)}
                          <Tag>分数 {candidate.score}</Tag>
                          {candidate.evidence?.project_number_match === true ? <Tag color="green">项目编号匹配</Tag> : null}
                          {candidate.evidence?.content_meaningful === true ? <Tag color="blue">正文有效</Tag> : null}
                          {candidate.is_attachment ? <Tag>附件</Tag> : null}
                        </Space>
                        <Typography.Link href={candidateUrl(candidate)} target="_blank" rel="noreferrer">
                          {candidate.label || candidateUrl(candidate)}
                        </Typography.Link>
                        {candidate.validation_error ? (
                          <Typography.Text type="danger">{candidate.validation_error}</Typography.Text>
                        ) : null}
                      </Space>
                      <Button
                        type="primary"
                        size="small"
                        icon={<CheckCircleOutlined />}
                        loading={actingId === selected.id}
                        onClick={() =>
                          resolveOne(selected, 'resolved', {
                            manual_source_url: candidateUrl(candidate),
                            note: '人工选择候选源公告并写回',
                          })
                        }
                      >
                        选择
                      </Button>
                    </div>
                  ))}
                </Space>
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无候选，点击重新寻源" />
              )}
            </Space>

            <pre className="source-review-evidence-json">{JSON.stringify(selected.evidence || {}, null, 2)}</pre>
            <Space direction="vertical" size={8} className="source-review-manual-box">
              <Typography.Text strong>人工写回原公告详情页</Typography.Text>
              <Input
                data-testid="manual-source-url-input"
                value={manualSourceUrl}
                onChange={(event) => setManualSourceUrl(event.target.value)}
                placeholder="粘贴真实公告详情 URL"
              />
              <Space wrap>
                <Button
                  type="primary"
                  icon={<CheckCircleOutlined />}
                  loading={actingId === selected.id}
                  disabled={!manualSourceUrl.trim()}
                  data-testid="manual-source-url-writeback"
                  onClick={() => resolveOne(selected, 'resolved', { manual_source_url: manualSourceUrl.trim() })}
                >
                  写回并确认
                </Button>
                {selected.final_url ? (
                  <Button
                    icon={<LinkOutlined />}
                    loading={actingId === selected.id}
                    onClick={() => resolveOne(selected, 'resolved', { apply_final_url: true })}
                  >
                    使用最终链接
                  </Button>
                ) : null}
              </Space>
            </Space>
          </Space>
        )}
      </Drawer>
    </Space>
  );
}
