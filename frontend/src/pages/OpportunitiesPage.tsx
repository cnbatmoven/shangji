import { useEffect, useMemo, useState } from 'react';
import {
  BellOutlined,
  CheckCircleOutlined,
  ClockCircleOutlined,
  EyeInvisibleOutlined,
  MailOutlined,
  PlusOutlined,
  ReloadOutlined,
  SearchOutlined,
  StarFilled,
  StarOutlined,
  TeamOutlined,
} from '@ant-design/icons';
import {
  Button,
  DatePicker,
  Descriptions,
  Drawer,
  Empty,
  Form,
  Input,
  List,
  Select,
  Space,
  Table,
  Tag,
  Timeline,
  Tooltip,
  Typography,
  message,
} from 'antd';
import dayjs from 'dayjs';
import {
  addOpportunityFollowUp,
  discoverOpportunities,
  getOpportunity,
  getOpportunityNotificationSettings,
  listOpportunities,
  notifyOpportunity,
  runOpportunityDeadlineReminders,
  updateOpportunity,
} from '../api/client';
import type {
  Opportunity,
  OpportunityNotificationSettings,
  OpportunityQuery,
  OpportunityStatus,
  OpportunityUpdate,
} from '../types';

interface OpportunitiesPageProps {
  initialQuery?: Partial<OpportunityQuery>;
  detailId?: string;
  onDetailChange?: (id?: string) => void;
}

type FormValues = {
  status: OpportunityStatus;
  owner_department?: string;
  owner_user?: string;
  collaborators?: string[];
  note?: string;
  abandon_reason?: string;
  is_favorite?: boolean;
  is_ignored?: boolean;
  suppress_reminder?: boolean;
  reminder_at?: dayjs.Dayjs;
  reminder_channels?: Array<'email' | 'wecom'>;
  notification_email?: string;
  follow_up?: string;
};

const pageSize = 50;

const statusOptions: Array<{ value: OpportunityStatus; label: string; color: string }> = [
  { value: 'new', label: '新发现', color: 'blue' },
  { value: 'followed', label: '已关注', color: 'gold' },
  { value: 'evaluating', label: '评估中', color: 'purple' },
  { value: 'preparing_bid', label: '准备投标', color: 'geekblue' },
  { value: 'abandoned', label: '已放弃', color: 'default' },
  { value: 'won', label: '已中标', color: 'green' },
  { value: 'lost', label: '未中标', color: 'red' },
];

const channelOptions = [
  { value: 'wecom', label: '企业微信' },
  { value: 'email', label: '邮件' },
];

const statusMap = new Map(statusOptions.map((item) => [item.value, item]));

function opportunityQuerySignature(value: Partial<OpportunityQuery>) {
  return JSON.stringify({
    q: value.q || '',
    status: value.status || '',
    owner_department: value.owner_department || '',
    owner_user: value.owner_user || '',
    favorite_only: Boolean(value.favorite_only),
    include_ignored: Boolean(value.include_ignored),
    reminder_due: Boolean(value.reminder_due),
  });
}

function opportunityFormFields(value: Partial<OpportunityQuery>): Partial<OpportunityQuery> {
  return {
    q: value.q,
    status: value.status,
    owner_department: value.owner_department,
    owner_user: value.owner_user,
  };
}

export default function OpportunitiesPage({ initialQuery: navigationQuery, detailId, onDetailChange }: OpportunitiesPageProps) {
  const [items, setItems] = useState<Opportunity[]>([]);
  const [total, setTotal] = useState(0);
  const initialQuery = useMemo(
    () => ({ page: 1, page_size: pageSize, ...(navigationQuery || {}) }),
    [navigationQuery],
  );
  const initialQuerySignature = useMemo(() => opportunityQuerySignature(initialQuery), [initialQuery]);
  const [query, setQuery] = useState<OpportunityQuery>(initialQuery);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [discovering, setDiscovering] = useState(false);
  const [notifying, setNotifying] = useState(false);
  const [reminding, setReminding] = useState(false);
  const [selected, setSelected] = useState<Opportunity | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [settings, setSettings] = useState<OpportunityNotificationSettings>();
  const [form] = Form.useForm<FormValues>();
  const [filterForm] = Form.useForm<OpportunityQuery>();
  const [followForm] = Form.useForm<{ content: string; created_by?: string }>();

  const activeCount = useMemo(
    () => items.filter((item) => !['abandoned', 'won', 'lost'].includes(item.status) && !item.is_ignored).length,
    [items],
  );
  const dueCount = useMemo(
    () =>
      items.filter(
        (item) =>
          item.reminder_at &&
          !item.reminder_sent_at &&
          !item.suppress_reminder &&
          !item.is_ignored &&
          dayjs(item.reminder_at).isBefore(dayjs()),
      ).length,
    [items],
  );

  const fetchData = async (next: OpportunityQuery = query) => {
    setLoading(true);
    try {
      const result = await listOpportunities({ ...next, page_size: pageSize });
      setItems(result.items);
      setTotal(result.total);
      setQuery({ ...next, page: result.page, page_size: result.page_size });
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载商机失败');
    } finally {
      setLoading(false);
    }
  };

  const fetchSettings = async () => {
    try {
      setSettings(await getOpportunityNotificationSettings());
    } catch {
      setSettings(undefined);
    }
  };

  useEffect(() => {
    filterForm.setFieldsValue(opportunityFormFields(initialQuery));
    fetchData(initialQuery);
    fetchSettings();
  }, [initialQuerySignature]);

  const openDetail = async (id: string, syncNavigation = true) => {
    if (syncNavigation && onDetailChange) {
      onDetailChange(id);
      return;
    }
    setDrawerOpen(true);
    try {
      const detail = await getOpportunity(id);
      setSelected(detail);
      form.setFieldsValue(toFormValues(detail));
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载商机详情失败');
    }
  };

  const closeDetail = () => {
    setDrawerOpen(false);
    setSelected(null);
    onDetailChange?.(undefined);
  };

  useEffect(() => {
    if (detailId) {
      openDetail(detailId, false);
      return;
    }
    setDrawerOpen(false);
    setSelected(null);
  }, [detailId]);

  const saveOpportunity = async () => {
    if (!selected) return;
    const values = await form.validateFields();
    setSaving(true);
    try {
      const payload = toUpdatePayload(values);
      const updated = await updateOpportunity(selected.id, payload);
      setSelected(updated);
      setItems((current) => current.map((item) => (item.id === updated.id ? updated : item)));
      form.setFieldsValue(toFormValues(updated));
      message.success('商机已更新');
    } catch (error) {
      message.error(error instanceof Error ? error.message : '保存商机失败');
    } finally {
      setSaving(false);
    }
  };

  const addFollowUp = async () => {
    if (!selected) return;
    const values = await followForm.validateFields();
    try {
      await addOpportunityFollowUp(selected.id, { action_type: 'note', ...values });
      followForm.resetFields();
      const updated = await getOpportunity(selected.id);
      setSelected(updated);
      setItems((current) => current.map((item) => (item.id === updated.id ? updated : item)));
      message.success('跟进记录已添加');
    } catch (error) {
      message.error(error instanceof Error ? error.message : '添加跟进失败');
    }
  };

  const syncNewOpportunities = async () => {
    setDiscovering(true);
    try {
      const result = await discoverOpportunities({ limit: 200 });
      message.success(`已生成 ${result.created} 条新发现，跳过 ${result.skipped} 条已存在商机`);
      await fetchData({ ...query, page: 1 });
    } catch (error) {
      message.error(error instanceof Error ? error.message : '同步新发现失败');
    } finally {
      setDiscovering(false);
    }
  };

  const sendNotification = async () => {
    if (!selected) return;
    setNotifying(true);
    try {
      const values = form.getFieldsValue();
      const channels: Array<'email' | 'wecom'> = values.reminder_channels?.length
        ? values.reminder_channels
        : ['wecom', 'email'];
      const response = await notifyOpportunity(selected.id, {
        channels,
        recipients: { email: values.notification_email },
      });
      const sent = response.items.filter((item) => item.status === 'sent').length;
      const skipped = response.items.filter((item) => item.status === 'skipped').length;
      if (sent) {
        message.success(`通知已发送 ${sent} 条`);
      } else if (skipped) {
        message.warning('通知通道未配置，已写入跳过日志');
      } else {
        message.error(response.items[0]?.error_message || '通知发送失败');
      }
      const updated = await getOpportunity(selected.id);
      setSelected(updated);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '发送通知失败');
    } finally {
      setNotifying(false);
    }
  };

  const runReminders = async () => {
    setReminding(true);
    try {
      const result = await runOpportunityDeadlineReminders(50);
      message.success(`扫描 ${result.scanned} 条，到达通知 ${result.notified} 条`);
      await fetchData(query);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '运行截止提醒失败');
    } finally {
      setReminding(false);
    }
  };

  const quickUpdate = async (record: Opportunity, payload: OpportunityUpdate) => {
    try {
      const updated = await updateOpportunity(record.id, payload);
      setItems((current) => current.map((item) => (item.id === updated.id ? updated : item)));
      if (selected?.id === updated.id) {
        setSelected(updated);
        form.setFieldsValue(toFormValues(updated));
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : '更新失败');
    }
  };

  return (
    <Space direction="vertical" size={16} className="page-stack opportunities-page">
      <div className="toolbar opportunity-toolbar">
        <Space wrap>
          <Tag color="blue">当前 {total}</Tag>
          <Tag color="green">推进中 {activeCount}</Tag>
          <Tag color={dueCount ? 'red' : 'default'}>待提醒 {dueCount}</Tag>
        </Space>
        <Space wrap>
          <Button icon={<PlusOutlined />} loading={discovering} onClick={syncNewOpportunities}>
            同步新发现
          </Button>
          <Button icon={<BellOutlined />} loading={reminding} onClick={runReminders}>
            运行截止提醒
          </Button>
          <Button icon={<ReloadOutlined />} onClick={() => fetchData(query)} />
        </Space>
      </div>

      <Form
        form={filterForm}
        layout="inline"
        className="filter-bar"
        onFinish={(values) => fetchData({ ...values, page: 1, page_size: pageSize })}
      >
        <Form.Item name="q" className="filter-item filter-search">
          <Input prefix={<SearchOutlined />} placeholder="项目、采购人、备注" allowClear />
        </Form.Item>
        <Form.Item name="status" className="filter-item filter-field">
          <Select placeholder="商机状态" allowClear options={statusOptions.map(({ value, label }) => ({ value, label }))} />
        </Form.Item>
        <Form.Item name="owner_department" className="filter-item filter-field">
          <Input placeholder="负责部门" allowClear />
        </Form.Item>
        <Form.Item name="owner_user" className="filter-item filter-field">
          <Input placeholder="负责人" allowClear />
        </Form.Item>
        <Form.Item className="filter-actions">
          <Space>
            <Button type="primary" htmlType="submit" icon={<SearchOutlined />}>
              查询
            </Button>
            <Button onClick={() => fetchData({ ...query, favorite_only: !query.favorite_only, page: 1 })}>
              {query.favorite_only ? '取消只看收藏' : '只看收藏'}
            </Button>
            <Button onClick={() => fetchData({ ...query, reminder_due: !query.reminder_due, page: 1 })}>
              {query.reminder_due ? '取消待提醒' : '待提醒'}
            </Button>
          </Space>
        </Form.Item>
      </Form>

      <Table
        rowKey="id"
        loading={loading}
        dataSource={items}
        pagination={{
          current: query.page || 1,
          pageSize,
          total,
          onChange: (page) => fetchData({ ...query, page, page_size: pageSize }),
          showSizeChanger: false,
        }}
        columns={[
          {
            title: '商机',
            dataIndex: ['tender', 'title'],
            render: (_value, record) => (
              <Space direction="vertical" size={4} className="opportunity-title-cell">
                <Button type="link" className="table-title-link" onClick={() => openDetail(record.id)}>
                  {record.tender?.title || record.tender_id}
                </Button>
                <Typography.Text type="secondary" ellipsis={{ tooltip: record.tender?.buyer_name }}>
                  {record.tender?.buyer_name || '未标注采购人'} · {record.tender?.source_name || '未知来源'}
                </Typography.Text>
              </Space>
            ),
          },
          {
            title: '状态',
            width: 130,
            render: (_, record) => statusTag(record.status),
          },
          {
            title: '负责人',
            width: 170,
            render: (_, record) => (
              <Space direction="vertical" size={2}>
                <Typography.Text>{record.owner_user || '-'}</Typography.Text>
                <Typography.Text type="secondary">{record.owner_department || '-'}</Typography.Text>
              </Space>
            ),
          },
          {
            title: '截止/提醒',
            width: 190,
            render: (_, record) => (
              <Space direction="vertical" size={2}>
                <Typography.Text>
                  {record.tender?.bid_deadline ? dayjs(record.tender.bid_deadline).format('MM-DD HH:mm') : '无截止时间'}
                </Typography.Text>
                <Typography.Text type={isReminderDue(record) ? 'danger' : 'secondary'}>
                  {record.suppress_reminder
                    ? '不再提醒'
                    : record.reminder_sent_at
                      ? `已提醒 ${dayjs(record.reminder_sent_at).format('MM-DD HH:mm')}`
                      : record.reminder_at
                        ? `提醒 ${dayjs(record.reminder_at).format('MM-DD HH:mm')}`
                        : '未设提醒'}
                </Typography.Text>
              </Space>
            ),
          },
          {
            title: '操作',
            width: 230,
            render: (_, record) => (
              <Space>
                <Tooltip title={record.is_favorite ? '取消收藏' : '收藏'}>
                  <Button
                    size="small"
                    icon={record.is_favorite ? <StarFilled /> : <StarOutlined />}
                    onClick={() => quickUpdate(record, { is_favorite: !record.is_favorite })}
                  />
                </Tooltip>
                <Tooltip title={record.is_ignored ? '取消忽略' : '忽略'}>
                  <Button
                    size="small"
                    icon={<EyeInvisibleOutlined />}
                    onClick={() => quickUpdate(record, { is_ignored: !record.is_ignored })}
                  />
                </Tooltip>
                <Tooltip title={record.suppress_reminder ? '恢复提醒' : '不再提醒'}>
                  <Button
                    size="small"
                    icon={<ClockCircleOutlined />}
                    onClick={() => quickUpdate(record, { suppress_reminder: !record.suppress_reminder })}
                  />
                </Tooltip>
                <Button size="small" type="primary" onClick={() => openDetail(record.id)}>
                  跟进
                </Button>
              </Space>
            ),
          },
        ]}
        locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无商机" /> }}
      />

      <Drawer
        title={selected?.tender?.title || '商机详情'}
        width={980}
        open={drawerOpen}
        onClose={closeDetail}
        extra={
          selected ? (
            <Space>
              <Button icon={<MailOutlined />} loading={notifying} onClick={sendNotification}>
                发送通知
              </Button>
              <Button type="primary" loading={saving} onClick={saveOpportunity}>
                保存
              </Button>
            </Space>
          ) : null
        }
      >
        {selected ? (
          <Space direction="vertical" size={18} className="detail-stack">
            <Descriptions bordered size="small" column={{ xs: 1, sm: 1, md: 2 }}>
              <Descriptions.Item label="状态">{statusTag(selected.status)}</Descriptions.Item>
              <Descriptions.Item label="采购人">{selected.tender?.buyer_name || '-'}</Descriptions.Item>
              <Descriptions.Item label="公告类型">{selected.tender?.announcement_type || '-'}</Descriptions.Item>
              <Descriptions.Item label="预算">{formatBudget(selected)}</Descriptions.Item>
              <Descriptions.Item label="截止时间">
                {selected.tender?.bid_deadline ? dayjs(selected.tender.bid_deadline).format('YYYY-MM-DD HH:mm') : '-'}
              </Descriptions.Item>
              <Descriptions.Item label="来源">
                {selected.tender?.source_url ? (
                  <Typography.Link href={selected.tender.source_url} target="_blank" rel="noreferrer">
                    打开公告
                  </Typography.Link>
                ) : (
                  '-'
                )}
              </Descriptions.Item>
            </Descriptions>

            <NotificationSettings settings={settings} />

            <Form form={form} layout="vertical" className="opportunity-form">
              <div className="opportunity-form-grid">
                <Form.Item name="status" label="商机状态" rules={[{ required: true }]}>
                  <Select options={statusOptions.map(({ value, label }) => ({ value, label }))} />
                </Form.Item>
                <Form.Item name="owner_department" label="负责部门">
                  <Input placeholder="如：品牌营销部" />
                </Form.Item>
                <Form.Item name="owner_user" label="负责人">
                  <Input placeholder="负责人姓名" />
                </Form.Item>
                <Form.Item name="collaborators" label="协作人">
                  <Select mode="tags" tokenSeparators={[',', '，']} placeholder="输入后回车" />
                </Form.Item>
                <Form.Item name="reminder_at" label="提醒时间">
                  <DatePicker showTime style={{ width: '100%' }} />
                </Form.Item>
                <Form.Item name="reminder_channels" label="提醒通道">
                  <Select mode="multiple" options={channelOptions} />
                </Form.Item>
              </div>
              <Form.Item name="notification_email" label="邮件收件人">
                <Input placeholder="name@example.com，多人用逗号分隔" />
              </Form.Item>
              <Form.Item name="note" label="备注">
                <Input.TextArea rows={3} placeholder="评估结论、客户关系、投标准备事项" />
              </Form.Item>
              <Form.Item name="abandon_reason" label="放弃原因">
                <Input.TextArea rows={2} placeholder="状态为已放弃时填写" />
              </Form.Item>
              <Form.Item name="follow_up" label="本次跟进说明">
                <Input.TextArea rows={2} placeholder="保存时同步写入跟进记录" />
              </Form.Item>
            </Form>

            <div className="opportunity-flags">
              <Button
                icon={selected.is_favorite ? <StarFilled /> : <StarOutlined />}
                onClick={() => quickUpdate(selected, { is_favorite: !selected.is_favorite })}
              >
                {selected.is_favorite ? '取消收藏' : '收藏'}
              </Button>
              <Button
                icon={<EyeInvisibleOutlined />}
                onClick={() => quickUpdate(selected, { is_ignored: !selected.is_ignored })}
              >
                {selected.is_ignored ? '取消忽略' : '忽略'}
              </Button>
              <Button
                icon={<BellOutlined />}
                onClick={() => quickUpdate(selected, { suppress_reminder: !selected.suppress_reminder })}
              >
                {selected.suppress_reminder ? '恢复提醒' : '不再提醒'}
              </Button>
            </div>

            <section>
              <Typography.Title level={5}>新增跟进</Typography.Title>
              <Form form={followForm} layout="vertical">
                <Form.Item name="content" rules={[{ required: true, message: '请输入跟进内容' }]}>
                  <Input.TextArea rows={3} placeholder="电话沟通、内部评审、材料准备进展" />
                </Form.Item>
                <Form.Item name="created_by">
                  <Input prefix={<TeamOutlined />} placeholder="记录人" />
                </Form.Item>
                <Button type="primary" onClick={addFollowUp}>
                  添加跟进
                </Button>
              </Form>
            </section>

            <section>
              <Typography.Title level={5}>跟进记录</Typography.Title>
              {selected.follow_ups?.length ? (
                <Timeline
                  items={selected.follow_ups.map((item) => ({
                    color: item.action_type === 'status_change' ? 'blue' : 'gray',
                    children: (
                      <Space direction="vertical" size={2}>
                        <Typography.Text>{item.content}</Typography.Text>
                        <Typography.Text type="secondary">
                          {dayjs(item.created_at).format('YYYY-MM-DD HH:mm')} {item.created_by || ''}
                        </Typography.Text>
                      </Space>
                    ),
                  }))}
                />
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无跟进记录" />
              )}
            </section>

            <section>
              <Typography.Title level={5}>通知日志</Typography.Title>
              <List
                dataSource={selected.notification_logs || []}
                locale={{ emptyText: '暂无通知日志' }}
                renderItem={(item) => (
                  <List.Item>
                    <List.Item.Meta
                      avatar={item.status === 'sent' ? <CheckCircleOutlined /> : <BellOutlined />}
                      title={
                        <Space>
                          <Tag color={item.channel === 'email' ? 'blue' : 'green'}>{channelLabel(item.channel)}</Tag>
                          <Tag color={notificationColor(item.status)}>{notificationStatusLabel(item.status)}</Tag>
                          <Typography.Text>{item.subject}</Typography.Text>
                        </Space>
                      }
                      description={
                        <Space direction="vertical" size={2}>
                          <Typography.Text type="secondary">
                            {dayjs(item.created_at).format('YYYY-MM-DD HH:mm')} · {item.recipient || '-'}
                          </Typography.Text>
                          {item.error_message ? <Typography.Text type="danger">{item.error_message}</Typography.Text> : null}
                        </Space>
                      }
                    />
                  </List.Item>
                )}
              />
            </section>
          </Space>
        ) : null}
      </Drawer>
    </Space>
  );
}

function statusTag(value: OpportunityStatus) {
  const item = statusMap.get(value);
  return <Tag color={item?.color || 'default'}>{item?.label || value}</Tag>;
}

function channelLabel(value: string) {
  if (value === 'wecom') return '企业微信';
  if (value === 'email') return '邮件';
  return value;
}

function notificationStatusLabel(value: string) {
  if (value === 'sent') return '已发送';
  if (value === 'skipped') return '未配置';
  if (value === 'failed') return '失败';
  return value;
}

function notificationColor(value: string) {
  if (value === 'sent') return 'green';
  if (value === 'skipped') return 'orange';
  if (value === 'failed') return 'red';
  return 'default';
}

function isReminderDue(record: Opportunity) {
  return Boolean(
    record.reminder_at &&
      !record.reminder_sent_at &&
      !record.suppress_reminder &&
      !record.is_ignored &&
      dayjs(record.reminder_at).isBefore(dayjs()),
  );
}

function formatBudget(record: Opportunity) {
  const amount = record.tender?.budget_amount;
  if (!amount) return '-';
  return `${Number(amount).toLocaleString('zh-CN')} ${record.tender?.currency || 'CNY'}`;
}

function toFormValues(record: Opportunity): FormValues {
  return {
    status: record.status,
    owner_department: record.owner_department,
    owner_user: record.owner_user,
    collaborators: record.collaborators || [],
    note: record.note,
    abandon_reason: record.abandon_reason,
    is_favorite: record.is_favorite,
    is_ignored: record.is_ignored,
    suppress_reminder: record.suppress_reminder,
    reminder_at: record.reminder_at ? dayjs(record.reminder_at) : undefined,
    reminder_channels: record.reminder_channels?.length ? record.reminder_channels : ['wecom', 'email'],
    notification_email: emailRecipient(record.notification_recipients),
  };
}

function toUpdatePayload(values: FormValues): OpportunityUpdate {
  const recipients: Record<string, unknown> = {};
  if (values.notification_email) {
    recipients.email = values.notification_email;
  }
  return {
    status: values.status,
    owner_department: values.owner_department,
    owner_user: values.owner_user,
    collaborators: values.collaborators || [],
    note: values.note,
    abandon_reason: values.abandon_reason,
    is_favorite: values.is_favorite,
    is_ignored: values.is_ignored,
    suppress_reminder: values.suppress_reminder,
    reminder_at: values.reminder_at ? values.reminder_at.toISOString() : null,
    reminder_channels: values.reminder_channels || [],
    notification_recipients: recipients,
    updated_by: values.owner_user,
    follow_up: values.follow_up,
  };
}

function emailRecipient(value: Record<string, unknown>) {
  const email = value?.email || value?.emails;
  if (Array.isArray(email)) return email.join(',');
  return typeof email === 'string' ? email : '';
}

function NotificationSettings({ settings }: { settings?: OpportunityNotificationSettings }) {
  if (!settings?.channels?.length) return null;
  return (
    <div className="opportunity-notification-status">
      <Space wrap>
        {settings.channels.map((item) => (
          <Tag key={item.channel} color={item.enabled && item.configured ? 'green' : item.configured ? 'orange' : 'red'}>
            {channelLabel(item.channel)} · {item.enabled && item.configured ? '可发送' : item.configured ? '未启用' : '未配置'}
          </Tag>
        ))}
      </Space>
    </div>
  );
}
