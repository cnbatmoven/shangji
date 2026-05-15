import { useEffect, useMemo, useRef, useState } from 'react';
import {
  CheckCircleOutlined,
  DeleteOutlined,
  LinkOutlined,
  PlusOutlined,
  ReloadOutlined,
  SaveOutlined,
  SyncOutlined,
  UploadOutlined,
} from '@ant-design/icons';
import {
  Alert,
  Button,
  Col,
  Collapse,
  Empty,
  Form,
  Input,
  InputNumber,
  Row,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  Upload,
  message,
} from 'antd';
import type { FormInstance } from 'antd';
import {
  acceptWechatMpOriginalNoticeCandidate,
  connectWechatMpDiscoveredSource,
  createJob,
  createWechatMpPublicSource,
  getWechatMpConfig,
  ignoreWechatMpDiscoveredSource,
  importWechatMpPublicLinks,
  listWechatMpDiscoveredSources,
  listWechatMpPublicLinks,
  retryWechatMpPublicLink,
  saveWechatMpConfig,
  syncWechatMpPublicSource,
  uploadWechatMpCsv,
  validateWechatMpConfig,
} from '../api/client';
import { getPublicApiBaseUrl } from '../runtimeConfig';
import {
  bookmarkletHref,
  candidateEvidenceString,
  candidateEvidenceText,
  candidateLookupUrl,
  defaultAccount,
  extractLinks,
  isCandidateSyncReady,
  preferredOriginalNoticeUrl,
  sourceTypeLabel,
  syncModeLabel,
  syncModeOptions,
  waitForJob,
} from './wechatMpHelpers';
import type {
  DiscoveredSourceCandidate,
  WechatMpArticleLink,
  WechatMpAccount,
  WechatMpConfigRead,
  WechatMpLinkQualityStatus,
  WechatMpOriginalNoticeCandidate,
  WechatMpPublicImportItem,
  WechatMpSyncItem,
  WechatMpSyncMode,
  WechatMpSyncResponse,
  WechatMpValidationResponse,
} from '../types';

type FormValues = {
  api_base_url: string;
  default_since_days: number;
  accounts: WechatMpAccount[];
};

type CsvFieldName = 'article_csv' | 'tender_csv';

type PublicImportValues = {
  linksText: string;
  source_name: string;
  region: string;
  industry: string;
  owner: string;
  priority: number;
  fetch_timeout_seconds: number;
  auto_detect_account: boolean;
  skip_existing: boolean;
};

export default function WechatMpPage() {
  const [form] = Form.useForm<FormValues>();
  const [publicForm] = Form.useForm<PublicImportValues>();
  const bookmarkletConsumed = useRef(false);
  const [config, setConfig] = useState<WechatMpConfigRead>();
  const [syncItems, setSyncItems] = useState<WechatMpSyncItem[]>([]);
  const [publicImportItems, setPublicImportItems] = useState<WechatMpPublicImportItem[]>([]);
  const [linkPool, setLinkPool] = useState<WechatMpArticleLink[]>([]);
  const [linkPoolTotal, setLinkPoolTotal] = useState(0);
  const [linkPoolPage, setLinkPoolPage] = useState(1);
  const [linkPoolPageSize, setLinkPoolPageSize] = useState(20);
  const [discoveredSources, setDiscoveredSources] = useState<DiscoveredSourceCandidate[]>([]);
  const [discoveredTotal, setDiscoveredTotal] = useState(0);
  const [discoveredPage, setDiscoveredPage] = useState(1);
  const [discoveredPageSize, setDiscoveredPageSize] = useState(20);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [publicImporting, setPublicImporting] = useState(false);
  const [creatingPublicSource, setCreatingPublicSource] = useState(false);
  const [loadingLinkPool, setLoadingLinkPool] = useState(false);
  const [loadingDiscovered, setLoadingDiscovered] = useState(false);
  const [connectingCandidateId, setConnectingCandidateId] = useState('');
  const [ignoringCandidateId, setIgnoringCandidateId] = useState('');
  const [retryingLinkId, setRetryingLinkId] = useState('');
  const [syncingPublicSourceId, setSyncingPublicSourceId] = useState('');
  const [acceptingCandidateId, setAcceptingCandidateId] = useState('');
  const [validating, setValidating] = useState(false);
  const [validation, setValidation] = useState<WechatMpValidationResponse>();
  const [uploadingField, setUploadingField] = useState('');

  const accounts = Form.useWatch('accounts', form) || [];
  const activeCount = accounts.filter((item) => item?.name).length;
  const apiCount = accounts.filter((item) => item?.sync_mode === 'wechat_freepublish_api').length;
  const csvCount = accounts.filter((item) => item?.sync_mode && item.sync_mode !== 'wechat_freepublish_api').length;
  const totalIngested = useMemo(
    () =>
      syncItems.reduce((sum, item) => sum + item.ingested, 0) +
      publicImportItems.filter((item) => item.status === 'ingested').length,
    [publicImportItems, syncItems],
  );
  const importedOriginalNoticeCount = useMemo(
    () => publicImportItems.filter((item) => item.status !== 'failed' && preferredOriginalNoticeUrl(item)).length,
    [publicImportItems],
  );

  const loadConfig = async () => {
    setLoading(true);
    try {
      const next = await getWechatMpConfig();
      setConfig(next);
      form.setFieldsValue({
        api_base_url: next.api_base_url,
        default_since_days: next.default_since_days,
        accounts: next.accounts.length ? next.accounts : [defaultAccount(1), defaultAccount(2)],
      });
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载微信公众号配置失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadConfig();
    loadDiscoveredSources();
    loadLinkPool();
  }, []);

  useEffect(() => {
    if (bookmarkletConsumed.current) {
      return;
    }
    const params = new URLSearchParams(window.location.search);
    const articleUrl = params.get('wechat_url');
    if (!articleUrl) {
      return;
    }
    bookmarkletConsumed.current = true;
    publicForm.setFieldsValue({ linksText: articleUrl });
    if (params.get('auto_import') === '1') {
      window.setTimeout(() => {
        const values = publicForm.getFieldsValue();
        importLinksWithValues({ ...values, linksText: articleUrl });
      }, 100);
    }
  }, []);

  const saveConfig = async () => {
    const values = await form.validateFields();
    setSaving(true);
    try {
      const saved = await saveWechatMpConfig({
        api_base_url: values.api_base_url,
        default_since_days: values.default_since_days,
        accounts: values.accounts,
      });
      setConfig(saved);
      message.success('微信公众号配置已保存');
    } catch (error) {
      message.error(error instanceof Error ? error.message : '保存配置失败');
    } finally {
      setSaving(false);
    }
  };

  const validateNow = async () => {
    setValidating(true);
    try {
      const next = await validateWechatMpConfig();
      setValidation(next);
      if (next.valid) {
        message.success('微信公众号配置校验通过');
      } else {
        message.warning('微信公众号配置还有需要补齐的项目');
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : '配置校验失败');
    } finally {
      setValidating(false);
    }
  };

  const uploadCsv = async (
    fieldName: number,
    targetField: CsvFieldName,
    file: File,
    setFieldValue: FormInstance<FormValues>['setFieldValue'],
  ) => {
    const key = `${fieldName}:${targetField}`;
    setUploadingField(key);
    try {
      const result = await uploadWechatMpCsv(file);
      setFieldValue(['accounts', fieldName, targetField], result.path);
      message.success('CSV 已上传并回填路径');
    } catch (error) {
      message.error(error instanceof Error ? error.message : 'CSV 上传失败');
    } finally {
      setUploadingField('');
    }
  };

  const syncNow = async () => {
    if (!config?.config_exists) {
      message.warning('请先保存微信公众号配置，再执行同步');
      return;
    }
    setSyncing(true);
    try {
      const job = await createJob({ kind: 'wechat_mp', limit: 20, pages: 1 });
      message.info('微信公众号同步任务已创建，正在后台执行');
      const finished = await waitForJob(job);
      if (finished.status === 'failed') {
        throw new Error(finished.error || '微信公众号同步任务失败');
      }
      const result = finished.result as WechatMpSyncResponse;
      setSyncItems(result.items);
      message.success(`同步完成，入库 ${result.total_ingested} 条`);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '同步失败');
    } finally {
      setSyncing(false);
    }
  };

  const importLinksWithValues = async (values: PublicImportValues) => {
    const links = extractLinks(values.linksText);
    if (!links.length) {
      message.warning('请粘贴至少一个微信公众号文章链接');
      return;
    }
    setPublicImporting(true);
    try {
      const result = await importWechatMpPublicLinks({
        links,
        source_name: values.source_name,
        auto_detect_account: values.auto_detect_account,
        skip_existing: values.skip_existing,
        region: values.region,
        industry: values.industry,
        owner: values.owner,
        priority: values.priority,
        fetch_timeout_seconds: values.fetch_timeout_seconds,
      });
      setPublicImportItems(result.items);
      await loadDiscoveredSources();
      await loadLinkPool(1, linkPoolPageSize);
      const originalNoticeCount = result.items.filter(
        (item) => item.status !== 'failed' && preferredOriginalNoticeUrl(item),
      ).length;
      const originalNoticeTip = originalNoticeCount
        ? `，已找到 ${originalNoticeCount} 条原公告，已优先返回原公告链接`
        : '';
      if (result.failed) {
        message.warning(
          `导入完成，入库 ${result.ingested} 条，重复 ${result.duplicates} 条，失败 ${result.failed} 条${originalNoticeTip}`,
        );
      } else {
        message.success(`导入完成，入库 ${result.ingested} 条，重复 ${result.duplicates} 条${originalNoticeTip}`);
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : '公开文章导入失败');
    } finally {
      setPublicImporting(false);
    }
  };

  const importPublicLinks = async () => {
    const values = await publicForm.validateFields();
    await importLinksWithValues(values);
  };

  const createPublicSource = async () => {
    const values = await publicForm.validateFields(['source_name', 'region', 'industry', 'owner', 'priority']);
    setCreatingPublicSource(true);
    try {
      const source = await createWechatMpPublicSource({
        name: values.source_name,
        region: values.region,
        industry: values.industry,
        owner: values.owner,
        priority: values.priority,
      });
      message.success(`已创建公众号来源：${source.name}`);
      await loadLinkPool();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '创建公众号来源失败');
    } finally {
      setCreatingPublicSource(false);
    }
  };

  const loadDiscoveredSources = async (nextPage = discoveredPage, nextPageSize = discoveredPageSize) => {
    setLoadingDiscovered(true);
    try {
      const result = await listWechatMpDiscoveredSources({
        status: 'pending_review',
        page: nextPage,
        page_size: nextPageSize,
      });
      setDiscoveredSources(result.items);
      setDiscoveredTotal(result.total);
      setDiscoveredPage(result.page || nextPage);
      setDiscoveredPageSize(result.page_size || nextPageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载候选数据源失败');
    } finally {
      setLoadingDiscovered(false);
    }
  };

  const connectDiscoveredSource = async (candidateId: string) => {
    setConnectingCandidateId(candidateId);
    try {
      const result = await connectWechatMpDiscoveredSource(candidateId);
      message.success(`已接入数据源：${result.source_name}`);
      await loadDiscoveredSources();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '接入候选数据源失败');
    } finally {
      setConnectingCandidateId('');
    }
  };

  const ignoreDiscoveredSource = async (candidateId: string) => {
    setIgnoringCandidateId(candidateId);
    try {
      await ignoreWechatMpDiscoveredSource(candidateId);
      message.success('已忽略候选数据源');
      await loadDiscoveredSources();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '忽略候选数据源失败');
    } finally {
      setIgnoringCandidateId('');
    }
  };

  const loadLinkPool = async (nextPage = linkPoolPage, nextPageSize = linkPoolPageSize) => {
    setLoadingLinkPool(true);
    try {
      const result = await listWechatMpPublicLinks({ page: nextPage, page_size: nextPageSize });
      setLinkPool(result.items);
      setLinkPoolTotal(result.total);
      setLinkPoolPage(result.page || nextPage);
      setLinkPoolPageSize(result.page_size || nextPageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载链接池失败');
    } finally {
      setLoadingLinkPool(false);
    }
  };

  const retryLink = async (linkId: string) => {
    setRetryingLinkId(linkId);
    try {
      const result = await retryWechatMpPublicLink(linkId);
      setPublicImportItems(result.items);
      await loadDiscoveredSources();
      await loadLinkPool();
      const originalNoticeCount = result.items.filter(
        (item) => item.status !== 'failed' && preferredOriginalNoticeUrl(item),
      ).length;
      const originalNoticeTip = originalNoticeCount
        ? `，已找到 ${originalNoticeCount} 条原公告，已优先返回原公告链接`
        : '';
      message.success(`重试完成，入库 ${result.ingested} 条，失败 ${result.failed} 条${originalNoticeTip}`);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '重试失败');
    } finally {
      setRetryingLinkId('');
    }
  };

  const syncPublicSource = async (sourceId: string) => {
    setSyncingPublicSourceId(sourceId);
    try {
      const result = await syncWechatMpPublicSource(sourceId, {
        statuses: ['pending', 'failed'],
        include_ingested: false,
        limit: 200,
        fetch_timeout_seconds: 20,
      });
      setPublicImportItems(result.items);
      await loadDiscoveredSources();
      await loadLinkPool();
      if (result.total === 0) {
        message.info('该公众号链接池暂无待同步文章');
      } else if (result.failed) {
        message.warning(`公众号同步完成，入库 ${result.ingested} 条，失败 ${result.failed} 条`);
      } else {
        message.success(`公众号同步完成，入库 ${result.ingested} 条`);
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : '同步公众号来源失败');
    } finally {
      setSyncingPublicSourceId('');
    }
  };

  const acceptOriginalNoticeCandidate = async (linkId: string, candidateId: string) => {
    setAcceptingCandidateId(candidateId);
    try {
      const result = await acceptWechatMpOriginalNoticeCandidate(linkId, candidateId, {
        selected_by: '数据运营',
        reingest: true,
      });
      setPublicImportItems(result.items);
      await loadLinkPool();
      await loadDiscoveredSources();
      message.success(`已确认原公告并重新入库 ${result.ingested} 条`);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '确认原公告失败');
    } finally {
      setAcceptingCandidateId('');
    }
  };

  const copyBookmarklet = async () => {
    try {
      await navigator.clipboard.writeText(bookmarkletHref);
      message.success('已复制书签脚本，可新建浏览器书签后粘贴到网址栏');
    } catch {
      message.info('当前浏览器不允许自动复制，请手动复制书签脚本');
    }
  };

  return (
    <Space direction="vertical" size={16} className="page-stack wechat-page" data-testid="wechat-mp-page">
      <div className="toolbar wechat-toolbar">
        <Space direction="vertical" size={2}>
          <Typography.Text strong>微信公众号接入</Typography.Text>
          <Typography.Text type="secondary" className="wechat-path">
            {config?.config_path || 'config/wechat-mp-sources.json'}
          </Typography.Text>
        </Space>
        <Space wrap>
          <Tag color={config?.config_exists ? 'green' : 'orange'}>{config?.config_exists ? '已保存' : '模板'}</Tag>
          <Button icon={<ReloadOutlined />} onClick={loadConfig} loading={loading} />
          <Button icon={<SaveOutlined />} type="primary" onClick={saveConfig} loading={saving}>
            保存配置
          </Button>
          <Button icon={<CheckCircleOutlined />} onClick={validateNow} loading={validating} disabled={!config?.config_exists}>
            校验配置
          </Button>
          <Button icon={<SyncOutlined />} onClick={syncNow} loading={syncing} disabled={!config?.config_exists}>
            立即同步
          </Button>
        </Space>
      </div>

      <Row gutter={[16, 16]}>
        <Col xs={24} sm={12} lg={6}>
          <Metric label="公众号" value={activeCount} />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Metric label="授权 API" value={apiCount} />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Metric label="清单导入" value={csvCount} />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Metric label="本次入库" value={totalIngested} />
        </Col>
      </Row>

      <div className="wechat-panel wechat-public-import" data-testid="wechat-public-import-panel">
        <div className="wechat-section-head">
          <Space direction="vertical" size={2}>
            <Typography.Text strong>公开文章全量导入</Typography.Text>
            <Typography.Text type="secondary">批量粘贴公众号文章链接，系统会按公众号沉淀来源，解析正文并回溯原始公告链接。</Typography.Text>
          </Space>
          <Button
            icon={<LinkOutlined />}
            type="primary"
            onClick={importPublicLinks}
            loading={publicImporting}
            data-testid="wechat-import-public-links"
          >
            导入文章链接
          </Button>
        </div>
        <Form
          form={publicForm}
          layout="vertical"
          className="wechat-public-form"
          initialValues={{
            source_name: '微信公众号公开文章',
            region: '全国',
            industry: '招投标',
            owner: '数据运营',
            priority: 3,
            fetch_timeout_seconds: 20,
            auto_detect_account: true,
            skip_existing: true,
          }}
        >
          <Form.Item name="linksText" label="文章链接" rules={[{ required: true, message: '请粘贴文章链接' }]}>
            <Input.TextArea
              rows={4}
              data-testid="wechat-public-links-textarea"
              placeholder="每行一个链接，可一次粘贴多篇：https://mp.weixin.qq.com/s/..."
              autoSize={{ minRows: 4, maxRows: 8 }}
            />
          </Form.Item>
          <Row gutter={[14, 0]}>
            <Col xs={24} lg={8}>
              <Form.Item name="source_name" label="入库来源" rules={[{ required: true }]}>
                <Input />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} lg={4}>
              <Form.Item name="region" label="地区">
                <Input />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} lg={4}>
              <Form.Item name="industry" label="行业">
                <Input />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} lg={4}>
              <Form.Item name="owner" label="负责人">
                <Input />
              </Form.Item>
            </Col>
            <Col xs={12} sm={6} lg={2}>
              <Form.Item name="priority" label="优先级">
                <InputNumber min={1} max={10} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col xs={12} sm={6} lg={2}>
              <Form.Item name="fetch_timeout_seconds" label="超时">
                <InputNumber min={5} max={60} style={{ width: '100%' }} addonAfter="秒" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} lg={4}>
              <Form.Item name="auto_detect_account" label="自动识别公众号" valuePropName="checked">
                <Switch />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} lg={4}>
              <Form.Item name="skip_existing" label="重复链接跳过" valuePropName="checked">
                <Switch />
              </Form.Item>
            </Col>
          </Row>
        </Form>
        <Space wrap>
          <Button onClick={createPublicSource} loading={creatingPublicSource}>
            创建公众号来源
          </Button>
          <Button icon={<ReloadOutlined />} onClick={() => loadLinkPool()} loading={loadingLinkPool}>
            刷新链接池
          </Button>
          <Button type="link" onClick={copyBookmarklet}>
            复制当前微信文章书签
          </Button>
        </Space>
        {importedOriginalNoticeCount > 0 && (
          <Alert
            showIcon
            type="success"
            className="wechat-original-notice-alert"
            message={`已找到 ${importedOriginalNoticeCount} 条原公告`}
            description="系统已优先返回并入库原公告链接；公众号文章只作为转载线索保留。"
          />
        )}
        {publicImportItems.length > 0 && (
          <Table
            className="wechat-table"
            data-testid="wechat-public-import-table"
            size="small"
            tableLayout="fixed"
            scroll={{ x: 1400 }}
            pagination={false}
            rowKey="input_url"
            dataSource={publicImportItems}
            expandable={{
              expandedRowRender: (record) =>
                renderOriginalNoticeCandidates(record.candidates, record.link_id, acceptOriginalNoticeCandidate, acceptingCandidateId),
              rowExpandable: (record) => Boolean(record.candidates?.length),
            }}
            columns={[
              {
                title: '状态',
                dataIndex: 'status',
                width: 90,
                render: (value: WechatMpPublicImportItem['status']) =>
                  value === 'ingested' ? (
                    <Tag color="green">已入库</Tag>
                  ) : value === 'duplicate' ? (
                    <Tag color="blue">重复</Tag>
                  ) : (
                    <Tag color="red">失败</Tag>
                  ),
              },
              {
                title: '质量',
                dataIndex: 'quality_status',
                width: 160,
                render: (value: WechatMpLinkQualityStatus, record) =>
                  wechatQualityTag(value, record.quality_reason, record.candidate_count),
              },
              { title: '公众号', dataIndex: 'account_name', width: 150, render: (value?: string) => value || '-' },
              {
                title: '文章',
                dataIndex: 'title',
                width: 330,
                render: (value: string, record) =>
                  record.input_url ? (
                    <Typography.Link className="wechat-cell-clamp" href={record.input_url} target="_blank" rel="noreferrer">
                      {value || record.input_url}
                    </Typography.Link>
                  ) : (
                    <Typography.Text className="wechat-cell-clamp">{value || record.input_url}</Typography.Text>
                  ),
              },
              {
                title: '原始公告',
                dataIndex: 'original_links',
                width: 160,
                render: (links: string[], record) => {
                  const originalNoticeUrl = preferredOriginalNoticeUrl(record);
                  return originalNoticeUrl ? (
                    <Space size={6}>
                      <Tag color="green">已找到</Tag>
                      <Typography.Link href={originalNoticeUrl} target="_blank" rel="noreferrer">
                        打开原公告
                      </Typography.Link>
                    </Space>
                  ) : (
                    <Tag>未发现</Tag>
                  );
                },
              },
              {
                title: '来源检索',
                dataIndex: 'source_lookup_url',
                width: 120,
                render: (value: string | undefined, record) =>
                  preferredOriginalNoticeUrl(record) ? (
                    <Tag>已定位</Tag>
                  ) : value ? (
                    <Typography.Link href={value} target="_blank" rel="noreferrer">
                      辅助检索
                    </Typography.Link>
                  ) : (
                    <Tag>无</Tag>
                  ),
              },
              { title: '项目编号', dataIndex: 'project_number', width: 160, render: (value?: string) => value || '-' },
              { title: '附件', dataIndex: 'attachment_count', width: 80 },
              {
                title: '错误',
                dataIndex: 'error',
                width: 220,
                render: (value?: string) => (value ? <Tag color="red">{value}</Tag> : <Tag>无</Tag>),
              },
            ]}
          />
        )}
      </div>

      <div className="wechat-panel">
        <div className="wechat-section-head">
          <Space direction="vertical" size={2}>
            <Typography.Text strong>公告来源线索</Typography.Text>
            <Typography.Text type="secondary">
              从公众号文章里的原始公告链接、平台名称、项目编号、采购主体和企业邮箱域名识别候选数据源，共 {discoveredTotal} 个待确认。
            </Typography.Text>
          </Space>
          <Button icon={<ReloadOutlined />} onClick={() => loadDiscoveredSources()} loading={loadingDiscovered} />
        </div>
        <Table
          className="wechat-table wechat-discovered-table"
          data-testid="wechat-discovered-source-table"
          size="small"
          tableLayout="fixed"
          scroll={{ x: 1340 }}
          rowKey="id"
          loading={loadingDiscovered}
          dataSource={discoveredSources}
          pagination={{
            current: discoveredPage,
            pageSize: discoveredPageSize,
            total: discoveredTotal,
            size: 'small',
            showSizeChanger: true,
            pageSizeOptions: ['10', '20', '50', '100'],
            showTotal: (value) => `共 ${value} 条`,
          }}
          onChange={(pagination) => {
            loadDiscoveredSources(pagination.current || 1, pagination.pageSize || discoveredPageSize);
          }}
          locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
          columns={[
            {
              title: '状态',
              dataIndex: 'status',
              width: 100,
              render: (value: DiscoveredSourceCandidate['status']) => sourceStatusTag(value),
            },
            {
              title: '候选来源',
              dataIndex: 'source_name',
              width: 240,
              render: (value: string, record) => (
                <div className="wechat-source-cell">
                  <Typography.Text className="wechat-cell-line" strong ellipsis={{ tooltip: value }}>
                    {value}
                  </Typography.Text>
                  <Typography.Text className="wechat-cell-line" type="secondary" ellipsis={{ tooltip: record.domain }}>
                    {record.domain}
                  </Typography.Text>
                </div>
              ),
            },
            { title: '类型', dataIndex: 'source_type', width: 140, render: sourceTypeLabel },
            {
              title: '入口',
              dataIndex: 'base_url',
              width: 170,
              render: (value: string) => (
                <Typography.Link href={value} target="_blank" rel="noreferrer">
                  打开来源
                </Typography.Link>
              ),
            },
            {
              title: '证据',
              key: 'evidence',
              width: 360,
              render: (_, record) => (
                <div className="wechat-source-cell">
                  <Space size={4} wrap>
                    <Tag color={isCandidateSyncReady(record) ? 'green' : 'orange'}>
                      {isCandidateSyncReady(record) ? '可接入公告源' : '待定位公告入口'}
                    </Tag>
                    {candidateEvidenceString(record, 'inferred_email_domain') && <Tag>企业官网线索</Tag>}
                  </Space>
                  <Typography.Text className="wechat-cell-clamp" ellipsis={{ tooltip: record.sample_title }}>
                    {record.sample_title || '-'}
                  </Typography.Text>
                  <Typography.Text className="wechat-cell-line" type="secondary" ellipsis>
                    {record.sample_project_number || record.sample_buyer_name || '未提取到项目编号'}
                  </Typography.Text>
                </div>
              ),
            },
            {
              title: '置信度',
              dataIndex: 'confidence',
              width: 90,
              render: (value: number) => <Tag color={value >= 85 ? 'green' : value >= 70 ? 'blue' : 'orange'}>{value}</Tag>,
            },
            { title: '发现次数', dataIndex: 'discovered_count', width: 90 },
            {
              title: '操作',
              key: 'actions',
              width: 150,
              render: (_, record) => {
                const syncReady = isCandidateSyncReady(record);
                return (
                  <Space>
                    {syncReady ? (
                      <Button
                        size="small"
                        type="primary"
                        loading={connectingCandidateId === record.id}
                        onClick={() => connectDiscoveredSource(record.id)}
                      >
                        接入
                      </Button>
                    ) : (
                      <Button size="small" href={candidateLookupUrl(record)} target="_blank" rel="noreferrer">
                        来源检索
                      </Button>
                    )}
                    <Button
                      size="small"
                      loading={ignoringCandidateId === record.id}
                      onClick={() => ignoreDiscoveredSource(record.id)}
                    >
                      忽略
                    </Button>
                  </Space>
                );
              },
            },
          ]}
        />
      </div>

      <div className="wechat-panel">
        <div className="wechat-section-head">
          <Space direction="vertical" size={2}>
            <Typography.Text strong>公众号文章链接池</Typography.Text>
            <Typography.Text type="secondary">共 {linkPoolTotal} 条，可按公众号来源重跑待同步文章。</Typography.Text>
          </Space>
          <Button icon={<ReloadOutlined />} onClick={() => loadLinkPool()} loading={loadingLinkPool} />
        </div>
        <Table
          className="wechat-table wechat-link-pool-table"
          data-testid="wechat-link-pool-table"
          size="small"
          tableLayout="fixed"
          scroll={{ x: 1340 }}
          rowKey="id"
          loading={loadingLinkPool}
          dataSource={linkPool}
          pagination={{
            current: linkPoolPage,
            pageSize: linkPoolPageSize,
            total: linkPoolTotal,
            size: 'small',
            showSizeChanger: true,
            pageSizeOptions: ['10', '20', '50', '100'],
            showTotal: (value) => `共 ${value} 条`,
          }}
          onChange={(pagination) => {
            loadLinkPool(pagination.current || 1, pagination.pageSize || linkPoolPageSize);
          }}
          locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
          expandable={{
            expandedRowRender: (record) =>
              renderOriginalNoticeCandidates(record.candidates, record.id, acceptOriginalNoticeCandidate, acceptingCandidateId),
            rowExpandable: (record) => Boolean(record.candidates?.length),
          }}
          columns={[
            {
              title: '状态',
              dataIndex: 'status',
              width: 90,
              render: (value: WechatMpArticleLink['status']) =>
                value === 'ingested' ? <Tag color="green">已入库</Tag> : <Tag color="red">失败</Tag>,
            },
            {
              title: '质量',
              dataIndex: 'quality_status',
              width: 160,
              render: (value: WechatMpLinkQualityStatus, record) =>
                wechatQualityTag(value, record.quality_reason, record.candidate_count),
            },
            { title: '公众号', dataIndex: 'account_name', width: 150, render: (value?: string) => value || '-' },
            {
              title: '文章',
              dataIndex: 'title',
              width: 360,
              render: (value: string, record) => (
                <Typography.Link className="wechat-cell-clamp" href={record.article_url} target="_blank" rel="noreferrer">
                  {value || record.article_url}
                </Typography.Link>
              ),
            },
            {
              title: '原始公告',
              dataIndex: 'original_notice_url',
              width: 110,
              render: (value: string | undefined, record) =>
                value ? (
                  <Typography.Link href={value} target="_blank" rel="noreferrer">
                    打开
                  </Typography.Link>
                ) : (
                  <Tag>未发现</Tag>
                ),
            },
            {
              title: '来源检索',
              dataIndex: 'source_lookup_url',
              width: 110,
              render: (value: string | undefined, record) =>
                record.original_notice_url ? (
                  <Tag>已定位</Tag>
                ) : value ? (
                  <Typography.Link href={value} target="_blank" rel="noreferrer">
                    辅助检索
                  </Typography.Link>
                ) : (
                  <Tag>无</Tag>
                ),
            },
            { title: '项目编号', dataIndex: 'project_number', width: 150, render: (value?: string) => value || '-' },
            { title: '附件', dataIndex: 'attachment_count', width: 70 },
            { title: '重试', dataIndex: 'retry_count', width: 70 },
            {
              title: '操作',
              key: 'actions',
              width: 180,
              render: (_, record) => (
                <Space size={6} wrap>
                  <Button
                    size="small"
                    disabled={record.status !== 'failed'}
                    loading={retryingLinkId === record.id}
                    onClick={() => retryLink(record.id)}
                  >
                    重试
                  </Button>
                  <Button
                    size="small"
                    icon={<SyncOutlined />}
                    disabled={!record.source_id}
                    loading={syncingPublicSourceId === record.source_id}
                    onClick={() => syncPublicSource(record.source_id)}
                  >
                    同步来源
                  </Button>
                </Space>
              ),
            },
          ]}
        />
      </div>

      {validation && (
        <div className="wechat-panel wechat-validation">
          <Alert
            showIcon
            type={validation.valid ? 'success' : 'error'}
            message={validation.valid ? '配置校验通过' : '配置校验未通过'}
          />
          <Space wrap className="wechat-validation-items">
            {validation.items.map((item) => (
              <Tag key={`${item.name}-${item.sync_mode}`} color={item.ok ? 'green' : 'red'}>
                {item.name}: {item.ok ? '正常' : item.errors.join('；')}
              </Tag>
            ))}
          </Space>
        </div>
      )}

      <Form
        form={form}
        layout="vertical"
        initialValues={{
          api_base_url: getPublicApiBaseUrl(),
          default_since_days: 2,
          accounts: [defaultAccount(1), defaultAccount(2)],
        }}
      >
        <div className="wechat-panel">
          <Row gutter={[14, 0]}>
            <Col xs={24} lg={16}>
              <Form.Item name="api_base_url" label="后端 API 地址" rules={[{ required: true }]}>
                <Input />
              </Form.Item>
            </Col>
            <Col xs={24} lg={8}>
              <Form.Item name="default_since_days" label="默认同步天数">
                <InputNumber min={0} max={365} style={{ width: '100%' }} addonAfter="天" />
              </Form.Item>
            </Col>
          </Row>
        </div>

        <Form.List name="accounts">
          {(fields, { add, remove }) => (
            <Space direction="vertical" size={12} className="page-stack">
              <div className="wechat-section-head">
                <Typography.Text strong>公众号配置</Typography.Text>
                <Button icon={<PlusOutlined />} onClick={() => add(defaultAccount(fields.length + 1))}>
                  添加公众号
                </Button>
              </div>

              <Collapse
                bordered={false}
                className="wechat-collapse"
                defaultActiveKey={fields.map((field) => String(field.key))}
                items={fields.map((field, index) => ({
                  key: String(field.key),
                  label: (
                    <Space wrap>
                      <Typography.Text strong>{accounts?.[field.name]?.name || `公众号 ${index + 1}`}</Typography.Text>
                      <Tag>{syncModeLabel(accounts?.[field.name]?.sync_mode)}</Tag>
                    </Space>
                  ),
                  extra: (
                    <Button
                      danger
                      type="text"
                      icon={<DeleteOutlined />}
                      onClick={(event) => {
                        event.stopPropagation();
                        remove(field.name);
                      }}
                    />
                  ),
                  children: <AccountFields fieldName={field.name} uploadingField={uploadingField} onUploadCsv={uploadCsv} />,
                }))}
              />
            </Space>
          )}
        </Form.List>
      </Form>

      <div className="wechat-panel">
        <div className="wechat-section-head">
          <Typography.Text strong>同步结果</Typography.Text>
          <Typography.Text type="secondary">最近一次手动同步</Typography.Text>
        </div>
        <Table
          size="small"
          pagination={false}
          rowKey="source_name"
          dataSource={syncItems}
          locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
          columns={[
            { title: '公众号', dataIndex: 'source_name' },
            { title: '模式', dataIndex: 'mode', width: 140, render: syncModeLabel },
            { title: '读取', dataIndex: 'fetched', width: 90 },
            { title: '入库', dataIndex: 'ingested', width: 90 },
            { title: '跳过', dataIndex: 'skipped', width: 90 },
            {
              title: '错误',
              dataIndex: 'errors',
              width: 220,
              render: (errors: string[]) => (errors?.length ? <Tag color="red">{errors[0]}</Tag> : <Tag>无</Tag>),
            },
          ]}
        />
      </div>
    </Space>
  );
}

function renderOriginalNoticeCandidates(
  candidates: WechatMpOriginalNoticeCandidate[] = [],
  linkId?: string,
  onAccept?: (linkId: string, candidateId: string) => void,
  acceptingCandidateId = '',
) {
  if (!candidates.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无候选原公告" />;
  }
  return (
    <div className="wechat-candidate-list">
      {candidates.map((candidate, index) => (
        <div className="wechat-candidate-row" key={candidate.id || `${candidate.url}-${index}`}>
          <Space size={6} wrap>
            {originalNoticeCandidateStatusTag(candidate)}
            <Tag>分数 {candidate.score}</Tag>
            {candidate.evidence?.project_number_match === true && <Tag color="green">项目编号匹配</Tag>}
            {candidate.evidence?.content_meaningful === true && <Tag color="blue">已校验正文</Tag>}
            {candidate.evidence?.render_attempted === true && <Tag color="purple">浏览器渲染</Tag>}
            {candidate.evidence?.manual_selected === true && <Tag color="gold">人工确认</Tag>}
            {candidate.is_attachment && <Tag>附件</Tag>}
            {linkId && candidate.id && candidate.validation_status !== 'accepted' && (
              <Button
                size="small"
                type="link"
                loading={acceptingCandidateId === candidate.id}
                onClick={() => onAccept?.(linkId, candidate.id as string)}
              >
                设为原公告
              </Button>
            )}
          </Space>
          <Typography.Link className="wechat-candidate-url" href={candidate.url} target="_blank" rel="noreferrer">
            {candidate.label || candidate.url}
          </Typography.Link>
          <div className="wechat-candidate-meta">
            <Typography.Text type="secondary">
              {candidateEvidenceText(candidate, 'page_title') || candidateEvidenceText(candidate, 'article_title') || '无页面标题证据'}
            </Typography.Text>
            {candidate.validation_error && (
              <Typography.Text type="danger">{candidate.validation_error}</Typography.Text>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

function originalNoticeCandidateStatusTag(candidate: WechatMpOriginalNoticeCandidate) {
  if (candidate.validation_status === 'accepted') {
    return <Tag color="green">已确认详情页</Tag>;
  }
  if (candidate.validation_status === 'rejected') {
    return <Tag color="red">已拒绝</Tag>;
  }
  if (candidate.validation_status === 'error') {
    return <Tag color="orange">校验失败</Tag>;
  }
  return <Tag>未校验</Tag>;
}

function wechatQualityTag(value?: WechatMpLinkQualityStatus, reason = '', candidateCount = 0) {
  const meta: Record<WechatMpLinkQualityStatus, { color: string; label: string }> = {
    confirmed_original: { color: 'green', label: '已确认原公告' },
    candidate_pending: { color: 'orange', label: candidateCount ? `候选 ${candidateCount}` : '候选待确认' },
    needs_review: { color: 'red', label: '缺原公告' },
    article_only: { color: 'default', label: '仅文章' },
    failed: { color: 'red', label: '失败' },
  };
  const current = meta[value || 'article_only'];
  return (
    <Tag color={current.color} title={reason || current.label}>
      {current.label}
    </Tag>
  );
}

function AccountFields({
  fieldName,
  uploadingField,
  onUploadCsv,
}: {
  fieldName: number;
  uploadingField: string;
  onUploadCsv: (
    fieldName: number,
    targetField: CsvFieldName,
    file: File,
    setFieldValue: FormInstance<FormValues>['setFieldValue'],
  ) => void;
}) {
  return (
    <Form.Item noStyle shouldUpdate>
      {({ getFieldValue, setFieldValue }) => {
        const mode = getFieldValue(['accounts', fieldName, 'sync_mode']) as WechatMpSyncMode;

        return (
          <Row gutter={[14, 0]}>
            <Col xs={24} lg={8}>
              <Form.Item name={[fieldName, 'name']} label="公众号名称" rules={[{ required: true }]}>
                <Input placeholder="投标信息微信公众号" />
              </Form.Item>
            </Col>
            <Col xs={24} lg={8}>
              <Form.Item name={[fieldName, 'wechat_id']} label="微信号 / 原始 ID">
                <Input placeholder="gh_xxx" />
              </Form.Item>
            </Col>
            <Col xs={24} lg={8}>
              <Form.Item name={[fieldName, 'sync_mode']} label="同步模式" rules={[{ required: true }]}>
                <Select options={syncModeOptions} />
              </Form.Item>
            </Col>

            <Col xs={24} lg={8}>
              <Form.Item name={[fieldName, 'region']} label="覆盖地区">
                <Input />
              </Form.Item>
            </Col>
            <Col xs={24} lg={8}>
              <Form.Item name={[fieldName, 'industry']} label="覆盖行业">
                <Input />
              </Form.Item>
            </Col>
            <Col xs={24} lg={8}>
              <Form.Item name={[fieldName, 'owner']} label="负责人">
                <Input />
              </Form.Item>
            </Col>

            {mode === 'wechat_freepublish_api' && (
              <>
                <Col xs={24} lg={8}>
                  <Form.Item name={[fieldName, 'app_id_env']} label="AppID 环境变量" rules={[{ required: true }]}>
                    <Input placeholder="WECHAT_MP_1_APP_ID" />
                  </Form.Item>
                </Col>
                <Col xs={24} lg={8}>
                  <Form.Item name={[fieldName, 'app_secret_env']} label="AppSecret 环境变量" rules={[{ required: true }]}>
                    <Input placeholder="WECHAT_MP_1_APP_SECRET" />
                  </Form.Item>
                </Col>
                <Col xs={24} lg={8}>
                  <Form.Item name={[fieldName, 'limit']} label="同步上限">
                    <InputNumber min={1} max={1000} style={{ width: '100%' }} addonAfter="篇" />
                  </Form.Item>
                </Col>
              </>
            )}

            {mode === 'article_csv' && (
              <>
                <Col xs={24} lg={16}>
                  <Form.Item label="文章清单 CSV" required>
                    <Space.Compact block>
                      <Form.Item name={[fieldName, 'article_csv']} noStyle rules={[{ required: true }]}>
                        <Input placeholder="data/wechat-mp/account-1.csv" />
                      </Form.Item>
                      <Upload
                        accept=".csv,text/csv"
                        showUploadList={false}
                        beforeUpload={(file) => {
                          onUploadCsv(fieldName, 'article_csv', file as File, setFieldValue);
                          return false;
                        }}
                      >
                        <Button
                          icon={<UploadOutlined />}
                          loading={uploadingField === `${fieldName}:article_csv`}
                        >
                          上传
                        </Button>
                      </Upload>
                    </Space.Compact>
                  </Form.Item>
                </Col>
                <Col xs={24} lg={8}>
                  <Form.Item name={[fieldName, 'fetch_article_html']} label="补全文章正文" valuePropName="checked">
                    <Switch />
                  </Form.Item>
                </Col>
              </>
            )}

            {mode === 'tender_csv' && (
              <Col xs={24} lg={24}>
                <Form.Item label="标准标讯 CSV" required>
                  <Space.Compact block>
                    <Form.Item name={[fieldName, 'tender_csv']} noStyle rules={[{ required: true }]}>
                      <Input placeholder="data/wechat-mp/tenders.csv" />
                    </Form.Item>
                    <Upload
                      accept=".csv,text/csv"
                      showUploadList={false}
                      beforeUpload={(file) => {
                        onUploadCsv(fieldName, 'tender_csv', file as File, setFieldValue);
                        return false;
                      }}
                    >
                      <Button icon={<UploadOutlined />} loading={uploadingField === `${fieldName}:tender_csv`}>
                        上传
                      </Button>
                    </Upload>
                  </Space.Compact>
                </Form.Item>
              </Col>
            )}

            <Col xs={24} lg={6}>
              <Form.Item name={[fieldName, 'since_days']} label="同步范围">
                <InputNumber min={0} max={365} style={{ width: '100%' }} addonAfter="天" />
              </Form.Item>
            </Col>
            <Col xs={24} lg={6}>
              <Form.Item name={[fieldName, 'crawl_interval_minutes']} label="同步间隔">
                <InputNumber min={10} style={{ width: '100%' }} addonAfter="分钟" />
              </Form.Item>
            </Col>
            <Col xs={24} lg={6}>
              <Form.Item name={[fieldName, 'priority']} label="优先级">
                <InputNumber min={1} max={10} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col xs={24} lg={6}>
              <Form.Item name={[fieldName, 'compliance_status']} label="合规状态">
                <Select
                  options={[
                    { value: 'confirmed', label: '已确认' },
                    { value: 'pending', label: '待确认' },
                    { value: 'paused', label: '暂停' },
                  ]}
                />
              </Form.Item>
            </Col>

            <Col xs={24} lg={12}>
              <Form.Item name={[fieldName, 'auth_basis']} label="授权依据">
                <Input.TextArea rows={3} />
              </Form.Item>
            </Col>
            <Col xs={24} lg={12}>
              <Form.Item name={[fieldName, 'notes']} label="备注">
                <Input.TextArea rows={3} />
              </Form.Item>
            </Col>

            <Form.Item name={[fieldName, 'base_url']} hidden>
              <Input />
            </Form.Item>
          </Row>
        );
      }}
    </Form.Item>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <div className="wechat-metric">
      <Typography.Text type="secondary">{label}</Typography.Text>
      <Typography.Title level={3}>{value}</Typography.Title>
    </div>
  );
}

function sourceStatusTag(value?: string) {
  if (value === 'connected') {
    return <Tag color="green">已接入</Tag>;
  }
  if (value === 'ignored') {
    return <Tag>已忽略</Tag>;
  }
  return <Tag color="orange">待确认</Tag>;
}
