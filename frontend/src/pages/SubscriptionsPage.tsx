import { useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import {
  BellOutlined,
  DeleteOutlined,
  EditOutlined,
  EyeOutlined,
  PauseCircleOutlined,
  PlayCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  SearchOutlined,
} from '@ant-design/icons';
import {
  Button,
  Descriptions,
  Drawer,
  Empty,
  Form,
  Input,
  InputNumber,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  message,
} from 'antd';
import dayjs from 'dayjs';
import {
  createSubscription,
  deleteSubscription,
  listSubscriptionMatches,
  listSubscriptions,
  updateSubscription,
} from '../api/client';
import { sourceTypeOptions } from '../sourceTypes';
import type { Subscription, Tender } from '../types';

type FormValues = {
  name: string;
  owner_department: string;
  owner_user?: string;
  match_mode: 'any' | 'all';
  keywords: string[];
  excluded_keywords: string[];
  regions: string[];
  source_types: string[];
  announcement_types: string[];
  min_budget_amount?: number;
  channels: string[];
  status: string;
};

const defaultValues: FormValues = {
  name: '',
  owner_department: '',
  owner_user: '',
  match_mode: 'any',
  keywords: [],
  excluded_keywords: [],
  regions: [],
  source_types: [],
  announcement_types: [],
  min_budget_amount: undefined,
  channels: ['企微'],
  status: 'active',
};

const ruleTemplates: Array<{ name: string; values: Partial<FormValues> }> = [
  {
    name: '智慧园区',
    values: {
      name: '智慧园区设备机会',
      keywords: ['智慧园区', '物联网', '智能化'],
      excluded_keywords: ['物业', '保洁'],
      source_types: ['government', 'official'],
    },
  },
  {
    name: '数据平台',
    values: {
      name: '数据平台相关项目',
      keywords: ['数据中台', '数据治理', '数据分析'],
      excluded_keywords: ['物业', '保洁'],
      source_types: ['government', 'official', 'enterprise'],
    },
  },
  {
    name: '营销服务',
    values: {
      name: '营销传播服务机会',
      keywords: ['营销', '宣传', '视频', '活动'],
      excluded_keywords: ['印刷耗材'],
      source_types: ['commercial_lead', 'third_party', 'media_account'],
    },
  },
  {
    name: '大额采购',
    values: {
      name: '大额采购机会',
      keywords: ['系统', '平台', '服务'],
      min_budget_amount: 500000,
      match_mode: 'any',
    },
  },
];

const channelOptions = ['企微', '钉钉', '飞书', '邮件'].map((item) => ({ value: item, label: item }));
const announcementTypeOptions = ['招标公告', '采购公告', '采购需求公告', '交易公告', '更正公告', '中标公告', '成交公告', '结果公告'].map(
  (item) => ({ value: item, label: item }),
);
const tokenSeparators = [',', '，', '\n'];

export default function SubscriptionsPage() {
  const [items, setItems] = useState<Subscription[]>([]);
  const [matches, setMatches] = useState<Tender[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [matchesLoading, setMatchesLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [matchesOpen, setMatchesOpen] = useState(false);
  const [editing, setEditing] = useState<Subscription | null>(null);
  const [activeSubscription, setActiveSubscription] = useState<Subscription | null>(null);
  const [form] = Form.useForm<FormValues>();
  const watchedValues = Form.useWatch([], form) as Partial<FormValues> | undefined;

  const activeCount = useMemo(() => items.filter((item) => item.status === 'active').length, [items]);
  const totalMatched = useMemo(() => items.reduce((sum, item) => sum + (item.matched_count || 0), 0), [items]);

  const fetchData = async () => {
    setLoading(true);
    try {
      setItems(await listSubscriptions());
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载订阅规则失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const openCreate = (template?: Partial<FormValues>) => {
    setEditing(null);
    form.setFieldsValue({ ...defaultValues, ...(template || {}) });
    setOpen(true);
  };

  const openEdit = (subscription: Subscription) => {
    setEditing(subscription);
    form.setFieldsValue({
      name: subscription.name,
      owner_department: subscription.owner_department,
      owner_user: subscription.owner_user,
      match_mode: subscription.match_mode,
      keywords: subscription.keywords || [],
      excluded_keywords: subscription.excluded_keywords || [],
      regions: subscription.regions || [],
      source_types: subscription.source_types || [],
      announcement_types: subscription.announcement_types || [],
      min_budget_amount: subscription.min_budget_amount ? Number(subscription.min_budget_amount) : undefined,
      channels: subscription.channels?.length ? subscription.channels : ['企微'],
      status: subscription.status,
    });
    setOpen(true);
  };

  const submit = async () => {
    const values = await form.validateFields();
    const payload = normalizePayload(values);
    setSaving(true);
    try {
      if (editing) {
        await updateSubscription(editing.id, payload);
        message.success('订阅规则已更新');
      } else {
        await createSubscription(payload);
        message.success('订阅规则已创建');
      }
      setOpen(false);
      setEditing(null);
      form.resetFields();
      fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '保存订阅规则失败');
    } finally {
      setSaving(false);
    }
  };

  const toggleStatus = async (subscription: Subscription) => {
    const nextStatus = subscription.status === 'active' ? 'paused' : 'active';
    try {
      await updateSubscription(subscription.id, { status: nextStatus });
      message.success(nextStatus === 'active' ? '订阅已启用' : '订阅已暂停');
      fetchData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '更新订阅状态失败');
    }
  };

  const remove = async (id: string) => {
    await deleteSubscription(id);
    message.success('订阅规则已删除');
    fetchData();
  };

  const openMatches = async (subscription: Subscription) => {
    setActiveSubscription(subscription);
    setMatchesOpen(true);
    setMatchesLoading(true);
    try {
      const data = await listSubscriptionMatches(subscription.id, 1, 30);
      setMatches(data.items);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载命中项目失败');
    } finally {
      setMatchesLoading(false);
    }
  };

  return (
    <Space direction="vertical" size={16} className="page-stack subscriptions-page">
      <div className="toolbar subscriptions-toolbar">
        <Space direction="vertical" size={2}>
          <Typography.Text strong>订阅规则</Typography.Text>
          <Typography.Text type="secondary">
            启用 {activeCount} 条规则，当前命中 {totalMatched} 条商机
          </Typography.Text>
        </Space>
        <Space wrap>
          {ruleTemplates.map((template) => (
            <Button key={template.name} onClick={() => openCreate(template.values)}>
              {template.name}
            </Button>
          ))}
          <Button type="primary" icon={<PlusOutlined />} onClick={() => openCreate()}>
            新增订阅
          </Button>
          <Button icon={<ReloadOutlined />} onClick={fetchData} loading={loading} />
        </Space>
      </div>

      <Table
        rowKey="id"
        loading={loading}
        dataSource={items}
        scroll={{ x: 1320 }}
        locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
        columns={[
          {
            title: '规则',
            dataIndex: 'name',
            width: 240,
            render: (value: string, record: Subscription) => (
              <Space direction="vertical" size={2}>
                <Button type="link" className="table-title-link" onClick={() => openEdit(record)}>
                  {value}
                </Button>
                <Typography.Text type="secondary">
                  {record.owner_department}
                  {record.owner_user ? ` / ${record.owner_user}` : ''}
                </Typography.Text>
              </Space>
            ),
          },
          {
            title: '命中条件',
            width: 340,
            render: (_: unknown, record: Subscription) => <RuleTags subscription={record} />,
          },
          {
            title: '过滤',
            width: 260,
            render: (_: unknown, record: Subscription) => <FilterTags subscription={record} />,
          },
          {
            title: '通知',
            dataIndex: 'channels',
            width: 150,
            render: (values: string[]) => <TagList values={values} icon={<BellOutlined />} emptyText="未配置" />,
          },
          {
            title: '命中',
            dataIndex: 'matched_count',
            width: 100,
            render: (value: number, record: Subscription) => (
              <Button type="link" size="small" onClick={() => openMatches(record)}>
                {value || 0} 条
              </Button>
            ),
          },
          {
            title: '状态',
            dataIndex: 'status',
            width: 100,
            render: (value: string) => <Tag color={value === 'active' ? 'green' : 'default'}>{value === 'active' ? '启用' : '暂停'}</Tag>,
          },
          {
            title: '更新时间',
            dataIndex: 'updated_at',
            width: 150,
            render: (value: string) => dayjs(value).format('YYYY-MM-DD HH:mm'),
          },
          {
            title: '操作',
            key: 'actions',
            fixed: 'right' as const,
            width: 230,
            render: (_: unknown, record: Subscription) => (
              <Space>
                <Button size="small" icon={<EyeOutlined />} onClick={() => openMatches(record)}>
                  命中
                </Button>
                <Button size="small" icon={<EditOutlined />} onClick={() => openEdit(record)}>
                  编辑
                </Button>
                <Button
                  size="small"
                  icon={record.status === 'active' ? <PauseCircleOutlined /> : <PlayCircleOutlined />}
                  onClick={() => toggleStatus(record)}
                >
                  {record.status === 'active' ? '暂停' : '启用'}
                </Button>
                <Popconfirm title="删除这条订阅规则？" onConfirm={() => remove(record.id)}>
                  <Button size="small" danger icon={<DeleteOutlined />} />
                </Popconfirm>
              </Space>
            ),
          },
        ]}
      />

      <Drawer
        title={editing ? '编辑订阅规则' : '新增订阅规则'}
        width={760}
        open={open}
        onClose={() => setOpen(false)}
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={submit} loading={saving}>
            保存
          </Button>
        }
      >
        <Space direction="vertical" size={14} className="page-stack">
          <Space wrap>
            {ruleTemplates.map((template) => (
              <Button key={template.name} size="small" onClick={() => form.setFieldsValue(template.values)}>
                {template.name}
              </Button>
            ))}
          </Space>

          <Form form={form} layout="vertical" initialValues={defaultValues}>
            <Space.Compact block>
              <Form.Item name="name" label="规则名称" rules={[{ required: true }]} className="subscription-half-field">
                <Input placeholder="数据平台相关项目" />
              </Form.Item>
              <Form.Item
                name="owner_department"
                label="所属部门"
                rules={[{ required: true }]}
                className="subscription-half-field"
              >
                <Input placeholder="销售一部" />
              </Form.Item>
            </Space.Compact>
            <Space.Compact block>
              <Form.Item name="owner_user" label="负责人" className="subscription-half-field">
                <Input placeholder="张三" />
              </Form.Item>
              <Form.Item name="status" label="状态" className="subscription-half-field">
                <Select
                  options={[
                    { value: 'active', label: '启用' },
                    { value: 'paused', label: '暂停' },
                  ]}
                />
              </Form.Item>
            </Space.Compact>
            <Form.Item name="match_mode" label="关键词关系">
              <Select
                options={[
                  { value: 'any', label: '任一关键词命中' },
                  { value: 'all', label: '全部关键词命中' },
                ]}
              />
            </Form.Item>
            <Form.Item name="keywords" label="关键词" rules={[{ required: true }]}>
              <Select mode="tags" tokenSeparators={tokenSeparators} placeholder="数据中台、数据治理、数据分析" />
            </Form.Item>
            <Form.Item name="excluded_keywords" label="排除词">
              <Select mode="tags" tokenSeparators={tokenSeparators} placeholder="物业、保洁、绿化" />
            </Form.Item>
            <Form.Item name="regions" label="地区">
              <Select mode="tags" tokenSeparators={tokenSeparators} placeholder="上海、广东、深圳" />
            </Form.Item>
            <Space.Compact block>
              <Form.Item name="source_types" label="来源类型" className="subscription-half-field">
                <Select mode="multiple" options={sourceTypeOptions.map(({ value, label }) => ({ value, label }))} />
              </Form.Item>
              <Form.Item name="announcement_types" label="公告类型" className="subscription-half-field">
                <Select mode="multiple" options={announcementTypeOptions} />
              </Form.Item>
            </Space.Compact>
            <Space.Compact block>
              <Form.Item name="min_budget_amount" label="最低预算" className="subscription-half-field">
                <InputNumber min={0} style={{ width: '100%' }} addonAfter="元" />
              </Form.Item>
              <Form.Item name="channels" label="通知渠道" className="subscription-half-field">
                <Select mode="multiple" options={channelOptions} />
              </Form.Item>
            </Space.Compact>
          </Form>

          <RulePreview values={watchedValues} />
        </Space>
      </Drawer>

      <Drawer
        title={activeSubscription ? `${activeSubscription.name} / 命中项目` : '命中项目'}
        width={860}
        open={matchesOpen}
        onClose={() => setMatchesOpen(false)}
      >
        <Table
          rowKey="id"
          size="small"
          loading={matchesLoading}
          dataSource={matches}
          locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
          columns={[
            {
              title: '项目',
              dataIndex: 'title',
              render: (value: string, record: Tender) => (
                <Space direction="vertical" size={2}>
                  <a href={record.source_url} target="_blank" rel="noreferrer">
                    {value}
                  </a>
                  <Typography.Text type="secondary">{record.buyer_name || record.source_name || '未知采购人'}</Typography.Text>
                  <TagList values={[...(record.keywords || []), ...(record.industry_tags || [])].slice(0, 4)} emptyText="" />
                </Space>
              ),
            },
            { title: '地区', dataIndex: 'region_name', width: 130, render: (value?: string) => value || '-' },
            { title: '类型', dataIndex: 'announcement_type', width: 130 },
            {
              title: '截止时间',
              dataIndex: 'bid_deadline',
              width: 150,
              render: (value?: string) => (value ? dayjs(value).format('YYYY-MM-DD HH:mm') : '-'),
            },
            {
              title: '操作',
              width: 90,
              render: (_: unknown, record: Tender) => (
                <Button type="link" icon={<SearchOutlined />} href={record.source_url} target="_blank" />
              ),
            },
          ]}
        />
      </Drawer>
    </Space>
  );
}

function normalizePayload(values: FormValues): Partial<Subscription> {
  return {
    ...values,
    channels: values.channels?.length ? values.channels : ['企微'],
    keywords: values.keywords || [],
    excluded_keywords: values.excluded_keywords || [],
    regions: values.regions || [],
    source_types: values.source_types || [],
    announcement_types: values.announcement_types || [],
    min_budget_amount: values.min_budget_amount || undefined,
  };
}

function RuleTags({ subscription }: { subscription: Subscription }) {
  return (
    <Space direction="vertical" size={4}>
      <Space size={[4, 4]} wrap>
        <Tag color="blue">{subscription.match_mode === 'all' ? '全部命中' : '任一命中'}</Tag>
        <TagList values={subscription.keywords} emptyText="未设置关键词" />
      </Space>
      {subscription.min_budget_amount ? (
        <Typography.Text type="secondary">预算不低于 {Number(subscription.min_budget_amount).toLocaleString('zh-CN')} 元</Typography.Text>
      ) : null}
    </Space>
  );
}

function FilterTags({ subscription }: { subscription: Subscription }) {
  const filters = [
    ...(subscription.excluded_keywords || []).map((item) => `排除 ${item}`),
    ...(subscription.regions || []).map((item) => `地区 ${item}`),
    ...(subscription.announcement_types || []).map((item) => `类型 ${item}`),
  ];
  return <TagList values={filters.slice(0, 6)} emptyText="不过滤" />;
}

function TagList({
  values,
  icon,
  emptyText = '-',
}: {
  values?: string[];
  icon?: ReactNode;
  emptyText?: string;
}) {
  const cleanValues = (values || []).filter(Boolean);
  if (!cleanValues.length) {
    return emptyText ? <Typography.Text type="secondary">{emptyText}</Typography.Text> : null;
  }
  return (
    <Space size={[4, 4]} wrap>
      {cleanValues.map((item) => (
        <Tag icon={icon} key={item}>
          {item}
        </Tag>
      ))}
    </Space>
  );
}

function RulePreview({ values }: { values?: Partial<FormValues> }) {
  const keywords = values?.keywords || [];
  const excluded = values?.excluded_keywords || [];
  return (
    <Descriptions bordered size="small" column={1} className="subscription-preview">
      <Descriptions.Item label="匹配">
        {keywords.length ? (
          <Space size={[4, 4]} wrap>
            <Tag color="blue">{values?.match_mode === 'all' ? '全部关键词' : '任一关键词'}</Tag>
            {keywords.map((item) => (
              <Tag key={item}>{item}</Tag>
            ))}
          </Space>
        ) : (
          <Typography.Text type="secondary">等待关键词</Typography.Text>
        )}
      </Descriptions.Item>
      <Descriptions.Item label="过滤">
        <Space size={[4, 4]} wrap>
          {excluded.map((item) => (
            <Tag color="red" key={item}>
              {item}
            </Tag>
          ))}
          {(values?.regions || []).map((item) => (
            <Tag color="gold" key={item}>
              {item}
            </Tag>
          ))}
          {(values?.announcement_types || []).map((item) => (
            <Tag key={item}>{item}</Tag>
          ))}
          {!excluded.length && !values?.regions?.length && !values?.announcement_types?.length ? (
            <Typography.Text type="secondary">不过滤</Typography.Text>
          ) : null}
        </Space>
      </Descriptions.Item>
      <Descriptions.Item label="通知">
        <TagList values={values?.channels} icon={<BellOutlined />} emptyText="未配置" />
      </Descriptions.Item>
    </Descriptions>
  );
}
