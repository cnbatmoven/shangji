import { useEffect, useMemo, useState } from 'react';
import {
  CheckCircleOutlined,
  EditOutlined,
  HistoryOutlined,
  LoginOutlined,
  PlusOutlined,
  ReloadOutlined,
  StopOutlined,
  SyncOutlined,
} from '@ant-design/icons';
import { Button, Descriptions, Drawer, Form, Input, InputNumber, Select, Space, Switch, Table, Tag, Typography, message } from 'antd';
import dayjs from 'dayjs';
import {
  completeSourceAuthorization,
  createSource,
  listSourceLogs,
  listSources,
  revokeSourceAuthorization,
  runSourceNow,
  startSourceAuthorization,
  updateSource,
} from '../api/client';
import type { SourceFilter } from '../navigation';
import { accessModeOptions, renderAccessModeTag, renderSourceTypeTag, sourceTypeOptions } from '../sourceTypes';
import type { SourceAuthorization, SourceRunLog, TenderSource } from '../types';
import { isSourceAbnormal, sourceNeedsAuthorization } from '../workbenchHealth';

type AccessMode = TenderSource['access_mode'];

interface SourcesPageProps {
  filter?: SourceFilter;
  sourceId?: string;
}

function runStatusTag(status?: string) {
  if (status === 'success') return <Tag color="green">成功</Tag>;
  if (status === 'failed') return <Tag color="red">失败</Tag>;
  if (status === 'partial_failed') return <Tag color="orange">部分失败</Tag>;
  return <Tag>暂无</Tag>;
}

function sourceHealthTag(source: TenderSource) {
  if (source.auth_status === 'expired' || source.auth_status === 'revoked' || source.auth_status === 'failed') {
    return <Tag color="orange">需授权</Tag>;
  }
  if (source.status === 'error' || source.last_run_status === 'failed' || source.last_run_status === 'partial_failed') {
    return <Tag color="red">异常</Tag>;
  }
  if (source.failure_count > 0) {
    return <Tag color="orange">波动</Tag>;
  }
  return <Tag color="green">正常</Tag>;
}

function authStatusTag(source: TenderSource) {
  const status = source.auth_status || (source.auth_required ? 'pending_login' : 'not_required');
  if (status === 'not_required') return <Tag>公开</Tag>;
  if (status === 'authorized') return <Tag color="green">已授权</Tag>;
  if (status === 'waiting_login') return <Tag color="blue">等待登录</Tag>;
  if (status === 'expired') return <Tag color="orange">已过期</Tag>;
  if (status === 'revoked') return <Tag color="red">已撤销</Tag>;
  if (status === 'failed') return <Tag color="red">校验失败</Tag>;
  return <Tag color="gold">待授权</Tag>;
}

function needsAuthorization(source: TenderSource) {
  return source.access_mode === 'authorized_account' || source.auth_required;
}

function filterSources(items: TenderSource[], filter?: SourceFilter) {
  if (filter === 'active') {
    return items.filter((item) => !sourceNeedsAuthorization(item) && !isSourceAbnormal(item));
  }
  if (filter === 'auth-required') {
    return items.filter(sourceNeedsAuthorization);
  }
  if (filter === 'abnormal') {
    return items.filter(isSourceAbnormal);
  }
  return items;
}

function sourceFilterLabel(filter: SourceFilter) {
  if (filter === 'active') return '可用来源';
  if (filter === 'auth-required') return '待授权来源';
  return '同步风险来源';
}

function configString(source: TenderSource, key: string) {
  const value = source.access_config?.[key];
  return typeof value === 'string' ? value : '';
}

function verificationUrl(source: TenderSource) {
  return configString(source, 'portal_notice_url') || configString(source, 'list_url') || source.base_url;
}

function clippedError(value?: string) {
  if (!value) {
    return '-';
  }
  return value.length > 80 ? `${value.slice(0, 80)}...` : value;
}

function defaultSourceFormValues() {
  return {
    access_mode: 'public_web' as AccessMode,
    access_config: {},
    priority: 5,
    crawl_interval_minutes: 240,
    auth_required: false,
    auth_status: 'not_required' as TenderSource['auth_status'],
    compliance_status: 'pending',
  };
}

export default function SourcesPage({ filter, sourceId }: SourcesPageProps) {
  const [items, setItems] = useState<TenderSource[]>([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [logOpen, setLogOpen] = useState(false);
  const [logLoading, setLogLoading] = useState(false);
  const [selectedSource, setSelectedSource] = useState<TenderSource>();
  const [editingSource, setEditingSource] = useState<TenderSource | null>(null);
  const [authSource, setAuthSource] = useState<TenderSource | null>(null);
  const [authInfo, setAuthInfo] = useState<SourceAuthorization | null>(null);
  const [logs, setLogs] = useState<SourceRunLog[]>([]);
  const [runningSourceId, setRunningSourceId] = useState('');
  const [authorizingSourceId, setAuthorizingSourceId] = useState('');
  const [authCompleting, setAuthCompleting] = useState(false);
  const [authRevoking, setAuthRevoking] = useState(false);
  const [form] = Form.useForm();
  const accessMode = (Form.useWatch('access_mode', form) || 'public_web') as AccessMode;
  const visibleItems = useMemo(() => filterSources(items, filter), [items, filter]);

  const fetchData = async () => {
    setLoading(true);
    try {
      setItems(await listSources());
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载数据源失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const submit = async () => {
    const values = await form.validateFields();
    if (editingSource) {
      await updateSource(editingSource.id, values);
      message.success('数据源配置已更新');
    } else {
      await createSource(values);
      message.success('数据源已创建');
    }
    setOpen(false);
    setEditingSource(null);
    form.resetFields();
    fetchData();
  };

  const openCreate = () => {
    setEditingSource(null);
    form.resetFields();
    form.setFieldsValue(defaultSourceFormValues());
    setOpen(true);
  };

  const openEdit = (source: TenderSource) => {
    setEditingSource(source);
    form.resetFields();
    form.setFieldsValue({
      ...source,
      access_config: source.access_config || {},
    });
    setOpen(true);
  };

  const handleAccessModeChange = (mode: AccessMode) => {
    form.setFieldsValue({
      access_config: mode === 'authorized_account' ? { credential_storage: 'manual_login' } : {},
      auth_required: mode === 'authorized_account',
      auth_status: mode === 'authorized_account' ? 'pending_login' : 'not_required',
      auth_basis: mode === 'authorized_account' ? '客户/供应商授权账号可见范围内采集' : undefined,
    });
  };

  const openSourceLogs = async (source: TenderSource) => {
    setSelectedSource(source);
    setLogOpen(true);
    setLogLoading(true);
    try {
      setLogs(await listSourceLogs(source.id));
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载来源日志失败');
    } finally {
      setLogLoading(false);
    }
  };

  useEffect(() => {
    if (!sourceId || !items.length) {
      return;
    }
    const source = items.find((item) => item.id === sourceId);
    if (source && selectedSource?.id !== source.id) {
      openSourceLogs(source);
    }
  }, [sourceId, items]);

  const openAuthorization = async (source: TenderSource, openLoginPage = false) => {
    setAuthSource(source);
    setAuthorizingSourceId(source.id);
    try {
      const info = await startSourceAuthorization(source.id, {
        authorized_by: source.owner,
        verification_url: verificationUrl(source),
      });
      setAuthInfo(info);
      if (info.hosted_browser_started) {
        message.success('已打开托管登录窗口，请在窗口中完成登录');
      } else if (openLoginPage && info.login_url) {
        window.open(info.login_url, '_blank', 'noopener,noreferrer');
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : '启动授权登录失败');
    } finally {
      setAuthorizingSourceId('');
    }
  };

  const completeAuthorization = async () => {
    if (!authSource) {
      return;
    }
    setAuthCompleting(true);
    try {
      const info = await completeSourceAuthorization(authSource.id, {
        authorized_by: authSource.owner,
        verification_url: verificationUrl(authSource),
        expires_in_hours: 168,
      });
      setAuthInfo(info);
      message.success('授权状态已更新');
      await fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '确认授权失败');
    } finally {
      setAuthCompleting(false);
    }
  };

  const revokeAuthorization = async () => {
    if (!authSource) {
      return;
    }
    setAuthRevoking(true);
    try {
      const info = await revokeSourceAuthorization(authSource.id, {
        revoked_by: authSource.owner,
        reason: '用户在数据源页面撤销授权',
      });
      setAuthInfo(info);
      message.success('授权已撤销');
      await fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '撤销授权失败');
    } finally {
      setAuthRevoking(false);
    }
  };

  const runSource = async (source: TenderSource) => {
    if (needsAuthorization(source) && source.auth_status !== 'authorized') {
      message.warning('该数据源需要先完成登录授权');
      await openAuthorization(source, true);
      return;
    }
    setRunningSourceId(source.id);
    try {
      const result = await runSourceNow(source.id, 20, 1);
      const item = result.items[0];
      if (item?.error) {
        message.warning(item.error);
      } else {
        const skippedText = result.total_skipped ? `，过滤 ${result.total_skipped} 条` : '';
        const updatedText = result.total_updated ? `，更新 ${result.total_updated} 条` : '';
        message.success(`同步完成：读取 ${result.total_fetched} 条，新增 ${result.total_ingested} 条${updatedText}${skippedText}`);
      }
      await fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '同步数据源失败');
    } finally {
      setRunningSourceId('');
    }
  };

  return (
    <Space direction="vertical" size={16} className="page-stack">
      <div className="toolbar">
        <Space>
          <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
            新增数据源
          </Button>
          <Button icon={<ReloadOutlined />} onClick={fetchData} />
        </Space>
        {filter ? <Tag color={filter === 'abnormal' ? 'red' : filter === 'auth-required' ? 'gold' : 'green'}>{sourceFilterLabel(filter)}</Tag> : null}
      </div>
      <Table
        rowKey="id"
        loading={loading}
        dataSource={visibleItems}
        scroll={{ x: 1760 }}
        columns={[
          { title: '名称', dataIndex: 'name', width: 220 },
          { title: '类型', dataIndex: 'source_type', width: 190, render: renderSourceTypeTag },
          { title: '接入模式', dataIndex: 'access_mode', width: 120, render: renderAccessModeTag },
          { title: '地区', dataIndex: 'region', width: 120 },
          { title: '行业', dataIndex: 'industry', width: 120 },
          { title: '负责人', dataIndex: 'owner', width: 120 },
          {
            title: '状态',
            dataIndex: 'status',
            width: 110,
            render: (value: string) => <Tag color={value === 'active' ? 'green' : 'orange'}>{value}</Tag>,
          },
          {
            title: '健康',
            key: 'health',
            width: 100,
            render: (_: unknown, record: TenderSource) => sourceHealthTag(record),
          },
          {
            title: '授权状态',
            key: 'auth_status',
            width: 120,
            render: (_: unknown, record: TenderSource) => authStatusTag(record),
          },
          {
            title: '合规',
            dataIndex: 'compliance_status',
            width: 120,
            render: (value: string) => {
              const color = value === 'confirmed' ? 'green' : value === 'paused' ? 'red' : 'orange';
              const label = value === 'confirmed' ? '已确认' : value === 'paused' ? '暂停' : '待确认';
              return <Tag color={color}>{label}</Tag>;
            },
          },
          {
            title: '间隔',
            dataIndex: 'crawl_interval_minutes',
            width: 100,
            render: (value: number) => `${value} 分钟`,
          },
          {
            title: '最近采集',
            dataIndex: 'last_crawled_at',
            width: 160,
            render: (value?: string) => (value ? dayjs(value).format('YYYY-MM-DD HH:mm') : '-'),
          },
          {
            title: '授权有效期',
            dataIndex: 'auth_session_expires_at',
            width: 160,
            render: (value?: string) => (value ? dayjs(value).format('YYYY-MM-DD HH:mm') : '-'),
          },
          {
            title: '最近结果',
            dataIndex: 'last_run_status',
            width: 120,
            render: runStatusTag,
          },
          {
            title: '最近错误',
            dataIndex: 'last_run_error',
            width: 240,
            render: (value?: string) => (
              <Typography.Text type={value ? 'danger' : 'secondary'}>{clippedError(value)}</Typography.Text>
            ),
          },
          { title: '失败次数', dataIndex: 'failure_count', width: 100 },
          {
            title: '操作',
            key: 'actions',
            fixed: 'right' as const,
            width: 310,
            render: (_: unknown, record: TenderSource) => (
              <Space>
                {needsAuthorization(record) && (
                  <Button
                    size="small"
                    icon={<LoginOutlined />}
                    loading={authorizingSourceId === record.id}
                    onClick={() => openAuthorization(record, true)}
                  >
                    授权
                  </Button>
                )}
                <Button
                  size="small"
                  icon={<SyncOutlined />}
                  loading={runningSourceId === record.id}
                  onClick={() => runSource(record)}
                >
                  同步
                </Button>
                <Button size="small" icon={<EditOutlined />} onClick={() => openEdit(record)}>
                  配置
                </Button>
                <Button size="small" icon={<HistoryOutlined />} onClick={() => openSourceLogs(record)} />
              </Space>
            ),
          },
        ]}
      />

      <Drawer
        title={`${selectedSource?.name || '数据源'} 运行日志`}
        width={720}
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
              title: '时间',
              dataIndex: 'created_at',
              width: 150,
              render: (value?: string) => (value ? dayjs(value).format('YYYY-MM-DD HH:mm') : '-'),
            },
            { title: '结果', dataIndex: 'status', width: 100, render: runStatusTag },
            { title: '读取', dataIndex: 'fetched', width: 80 },
            { title: '新增', dataIndex: 'ingested', width: 80 },
            { title: '更新', dataIndex: 'updated', width: 80 },
            { title: '过滤', dataIndex: 'skipped', width: 80 },
            {
              title: '错误',
              dataIndex: 'error_message',
              render: (value?: string) => (
                <Typography.Text type={value ? 'danger' : 'secondary'}>{value || '-'}</Typography.Text>
              ),
            },
          ]}
        />
      </Drawer>

      <Drawer
        title={`${authSource?.name || '数据源'} 授权登录`}
        width={560}
        open={Boolean(authSource)}
        onClose={() => {
          setAuthSource(null);
          setAuthInfo(null);
        }}
      >
        <Space direction="vertical" size={16} className="page-stack">
          <Descriptions column={1} bordered size="small">
            <Descriptions.Item label="授权状态">
              {authSource ? authStatusTag({ ...authSource, auth_status: authInfo?.auth_status || authSource.auth_status }) : '-'}
            </Descriptions.Item>
            <Descriptions.Item label="登录入口">
              {authInfo?.login_url ? (
                <Typography.Link href={authInfo.login_url} target="_blank" rel="noreferrer">
                  {authInfo.login_url}
                </Typography.Link>
              ) : (
                '-'
              )}
            </Descriptions.Item>
            <Descriptions.Item label="验证页面">
              {authInfo?.verification_url ? (
                <Typography.Link href={authInfo.verification_url} target="_blank" rel="noreferrer">
                  {authInfo.verification_url}
                </Typography.Link>
              ) : (
                '-'
              )}
            </Descriptions.Item>
            <Descriptions.Item label="授权人">{authInfo?.authorized_by || authSource?.owner || '-'}</Descriptions.Item>
            <Descriptions.Item label="托管浏览器">
              {authInfo?.hosted_browser_started ? <Tag color="blue">已打开</Tag> : <Tag>未启动</Tag>}
            </Descriptions.Item>
            <Descriptions.Item label="有效期">
              {authInfo?.expires_at ? dayjs(authInfo.expires_at).format('YYYY-MM-DD HH:mm') : '-'}
            </Descriptions.Item>
            <Descriptions.Item label="状态说明">{authInfo?.message || '-'}</Descriptions.Item>
          </Descriptions>

          <Space wrap>
            <Button
              icon={<LoginOutlined />}
              disabled={!authInfo?.login_url}
              onClick={() => authInfo?.login_url && window.open(authInfo.login_url, '_blank', 'noopener,noreferrer')}
            >
              打开登录页
            </Button>
            <Button
              type="primary"
              icon={<CheckCircleOutlined />}
              loading={authCompleting}
              disabled={!authSource}
              onClick={completeAuthorization}
            >
              我已完成登录
            </Button>
            <Button
              danger
              icon={<StopOutlined />}
              loading={authRevoking}
              disabled={!authSource || authInfo?.auth_status === 'not_required'}
              onClick={revokeAuthorization}
            >
              撤销授权
            </Button>
          </Space>
        </Space>
      </Drawer>

      <Drawer
        title={editingSource ? '编辑数据源配置' : '新增数据源'}
        width={620}
        open={open}
        onClose={() => {
          setOpen(false);
          setEditingSource(null);
        }}
      >
        <Form
          form={form}
          layout="vertical"
          initialValues={defaultSourceFormValues()}
        >
          <Form.Item name="name" label="来源名称" rules={[{ required: true }]}>
            <Input placeholder="例如：中国政府采购网" />
          </Form.Item>
          <Form.Item name="source_type" label="来源类型" rules={[{ required: true }]}>
            <Select
              options={sourceTypeOptions.map((item) => ({
                value: item.value,
                label: item.label,
              }))}
            />
          </Form.Item>
          <Form.Item name="access_mode" label="接入模式" rules={[{ required: true }]}>
            <Select
              onChange={handleAccessModeChange}
              options={accessModeOptions.map((item) => ({
                value: item.value,
                label: item.label,
              }))}
            />
          </Form.Item>
          <Form.Item name="base_url" label="入口 URL" rules={[{ required: true, type: 'url' }]}>
            <Input placeholder="https://..." />
          </Form.Item>
          {renderAccessConfigFields(accessMode)}
          <Form.Item name="region" label="覆盖地区">
            <Input placeholder="全国 / 上海市 / 广东省" />
          </Form.Item>
          <Form.Item name="industry" label="覆盖行业">
            <Input placeholder="信息化 / 电力 / 医疗" />
          </Form.Item>
          <Form.Item name="priority" label="优先级">
            <InputNumber min={1} max={10} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="owner" label="负责人" rules={[{ required: true }]}>
            <Input placeholder="业务或数据源维护人" />
          </Form.Item>
          <Form.Item name="compliance_status" label="合规状态" initialValue="pending" rules={[{ required: true }]}>
            <Select
              options={[
                { value: 'pending', label: '待确认' },
                { value: 'confirmed', label: '已确认' },
                { value: 'paused', label: '暂停接入' },
              ]}
            />
          </Form.Item>
          <Form.Item name="crawl_interval_minutes" label="采集间隔">
            <InputNumber min={10} style={{ width: '100%' }} addonAfter="分钟" />
          </Form.Item>
          <Form.Item name="auth_required" label="需要授权账号" valuePropName="checked">
            <Switch />
          </Form.Item>
          <Form.Item name="auth_basis" label="授权依据">
            <Input.TextArea rows={3} placeholder="需要登录、客户授权或商业 API 时填写" />
          </Form.Item>
          <Form.Item name="notes" label="备注">
            <Input.TextArea rows={4} />
          </Form.Item>
          <Button type="primary" icon={<PlusOutlined />} onClick={submit} block>
            {editingSource ? '保存配置' : '保存数据源'}
          </Button>
        </Form>
      </Drawer>
    </Space>
  );
}

function renderAccessConfigFields(mode: AccessMode) {
  if (mode === 'email_subscription') {
    return (
      <Space direction="vertical" size={0} className="page-stack">
        <Typography.Text strong>邮件订阅配置</Typography.Text>
        <Form.Item name={['access_config', 'mailbox']} label="接收邮箱">
          <Input placeholder="tender-notice@example.com" />
        </Form.Item>
        <Form.Item name={['access_config', 'folder']} label="邮箱目录">
          <Input placeholder="招标公告 / Inbox" />
        </Form.Item>
        <Form.Item name={['access_config', 'sender_filter']} label="发件人过滤">
          <Input placeholder="@example.com; notice@portal.com" />
        </Form.Item>
        <Form.Item name={['access_config', 'subject_keywords']} label="主题关键词">
          <Input placeholder="招标; 采购; 中标; 变更" />
        </Form.Item>
        <Form.Item name={['access_config', 'attachment_policy']} label="附件处理">
          <Select
            options={[
              { value: 'archive_all', label: '归档全部附件' },
              { value: 'notice_only', label: '只归档公告附件' },
              { value: 'link_only', label: '只提取正文链接' },
            ]}
          />
        </Form.Item>
        <Form.Item name={['access_config', 'link_extraction_rule']} label="链接抽取规则">
          <Input placeholder="正文中的公告详情链接 / 阅读原文链接" />
        </Form.Item>
      </Space>
    );
  }

  if (mode === 'file_import') {
    return (
      <Space direction="vertical" size={0} className="page-stack">
        <Typography.Text strong>文件导入配置</Typography.Text>
        <Form.Item name={['access_config', 'file_formats']} label="文件格式">
          <Select
            mode="multiple"
            options={[
              { value: 'csv', label: 'CSV' },
              { value: 'xlsx', label: 'Excel' },
              { value: 'pdf', label: 'PDF' },
              { value: 'docx', label: 'Word' },
            ]}
          />
        </Form.Item>
        <Form.Item name={['access_config', 'template_name']} label="导入模板">
          <Input placeholder="tender-import-template.csv" />
        </Form.Item>
        <Form.Item name={['access_config', 'upload_channel']} label="导入通道">
          <Select
            options={[
              { value: 'manual_upload', label: '人工上传' },
              { value: 'shared_folder', label: '共享目录' },
              { value: 'sftp', label: 'SFTP' },
              { value: 'third_party_package', label: '第三方数据包' },
            ]}
          />
        </Form.Item>
        <Form.Item name={['access_config', 'import_owner']} label="导入负责人">
          <Input placeholder="数据运营 / 业务负责人" />
        </Form.Item>
        <Form.Item name={['access_config', 'filename_rule']} label="文件命名规则">
          <Input placeholder="来源_日期_批次.csv" />
        </Form.Item>
      </Space>
    );
  }

  if (mode === 'authorized_account') {
    return (
      <Space direction="vertical" size={0} className="page-stack">
        <Typography.Text strong>授权账号配置</Typography.Text>
        <Form.Item name={['access_config', 'portal_login_url']} label="登录入口" rules={[{ type: 'url' }]}>
          <Input placeholder="https://portal.example.com/login" />
        </Form.Item>
        <Form.Item name={['access_config', 'portal_notice_url']} label="授权后公告页" rules={[{ type: 'url' }]}>
          <Input placeholder="https://portal.example.com/tenders" />
        </Form.Item>
        <Form.Item name={['access_config', 'account_owner']} label="账号授权方">
          <Input placeholder="客户名称 / 供应商账号所属方" />
        </Form.Item>
        <Form.Item name={['access_config', 'auth_scope']} label="授权范围">
          <Input.TextArea rows={2} placeholder="仅采集该账号可见的公告、附件和项目状态" />
        </Form.Item>
        <Form.Item name={['access_config', 'credential_storage']} label="凭据保管方式">
          <Select
            options={[
              { value: 'manual_login', label: '人工登录' },
              { value: 'hosted_browser', label: '系统托管登录' },
              { value: 'env_secret', label: '环境变量密钥' },
              { value: 'vault', label: '密钥库' },
              { value: 'oauth_token', label: '授权令牌' },
            ]}
          />
        </Form.Item>
        <Form.Item name={['access_config', 'mfa_owner']} label="二次验证联系人">
          <Input placeholder="姓名 / 部门 / 联系方式" />
        </Form.Item>
        <Form.Item name={['access_config', 'session_refresh']} label="登录态刷新策略">
          <Input placeholder="人工刷新 / 每周确认 / API token 自动续期" />
        </Form.Item>
      </Space>
    );
  }

  return (
    <Space direction="vertical" size={0} className="page-stack">
      <Typography.Text strong>公开页配置</Typography.Text>
      <Form.Item name={['access_config', 'list_url']} label="公告列表 URL" rules={[{ type: 'url' }]}>
        <Input placeholder="https://example.com/notices" />
      </Form.Item>
      <Form.Item name={['access_config', 'public_api_url']} label="公开搜索接口" rules={[{ type: 'url' }]}>
        <Input placeholder="https://example.com/api/search" />
      </Form.Item>
      <Form.Item name={['access_config', 'detail_url_pattern']} label="详情 URL 模板">
        <Input placeholder="https://example.com/notice/{id}" />
      </Form.Item>
      <Form.Item name={['access_config', 'list_selector']} label="列表选择器">
        <Input placeholder=".notice-list a / table tr" />
      </Form.Item>
      <Form.Item name={['access_config', 'detail_selector']} label="正文选择器">
        <Input placeholder=".article-content / #content" />
      </Form.Item>
      <Form.Item name={['access_config', 'pagination_rule']} label="分页规则">
        <Input placeholder="?page={page} / /page/{page}" />
      </Form.Item>
    </Space>
  );
}
