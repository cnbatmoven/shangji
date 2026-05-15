import { useEffect, useState } from 'react';
import { LinkOutlined, ReloadOutlined, SearchOutlined } from '@ant-design/icons';
import {
  Button,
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
  Tooltip,
  Typography,
  message,
} from 'antd';
import dayjs from 'dayjs';
import { getArchivedTender, listArchivedTenders } from '../api/client';
import type { TenderArchive, TenderArchiveQuery } from '../types';

const archivePageSize = 50;

const categoryOptions = [
  '品牌营销',
  '广告媒介',
  '内容视频',
  '活动赛事',
  '工程建设',
  '设计制作',
  '信息化数据',
  '土地资产',
  '运营服务',
  '结果变更',
  '其他机会',
].map((item) => ({ value: item, label: item }));

type ArchiveAttachment = {
  source_url?: string;
  file_name?: string;
  file_type?: string;
  storage_path?: string;
  status?: string;
};

export default function ArchivedTendersPage() {
  const [form] = Form.useForm<TenderArchiveQuery>();
  const [items, setItems] = useState<TenderArchive[]>([]);
  const [query, setQuery] = useState<TenderArchiveQuery>({ page: 1, page_size: archivePageSize });
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [selected, setSelected] = useState<TenderArchive | null>(null);

  const fetchData = async (nextQuery = query) => {
    setLoading(true);
    try {
      const data = await listArchivedTenders(nextQuery);
      setItems(data.items);
      setTotal(data.total);
      setQuery(nextQuery);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载归档公告失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const openDetail = async (id: string) => {
    setDetailLoading(true);
    try {
      setSelected(await getArchivedTender(id));
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载归档详情失败');
    } finally {
      setDetailLoading(false);
    }
  };

  const attachments = attachmentPayload(selected);

  return (
    <Space direction="vertical" size={16} className="page-stack archive-page">
      <Form
        form={form}
        layout="inline"
        className="filter-bar"
        onFinish={(values) => fetchData({ ...values, page: 1, page_size: archivePageSize })}
      >
        <Form.Item name="q" className="filter-item filter-search">
          <Input prefix={<SearchOutlined />} placeholder="项目、采购人、关键词" allowClear />
        </Form.Item>
        <Form.Item name="region_name" className="filter-item filter-field">
          <Input placeholder="地区" allowClear />
        </Form.Item>
        <Form.Item name="announcement_type" className="filter-item filter-field">
          <Input placeholder="公告类型" allowClear />
        </Form.Item>
        <Form.Item name="category" className="filter-item filter-field">
          <Select placeholder="品类" allowClear showSearch optionFilterProp="label" options={categoryOptions} />
        </Form.Item>
        <Form.Item className="filter-actions">
          <Space wrap>
            <Button type="primary" htmlType="submit" icon={<SearchOutlined />}>
              查询
            </Button>
            <Button
              onClick={() => {
                form.resetFields();
                fetchData({ page: 1, page_size: archivePageSize });
              }}
            >
              清空
            </Button>
            <Button icon={<ReloadOutlined />} onClick={() => fetchData({ ...query, page: 1 })} />
          </Space>
        </Form.Item>
      </Form>

      <div className="toolbar archive-toolbar">
        <Space direction="vertical" size={2}>
          <Typography.Text strong>归档公告</Typography.Text>
          <Typography.Text type="secondary">
            已归档 {total} 条，当前显示 {items.length} 条；收藏公告不会被自动归档。
          </Typography.Text>
        </Space>
        <Tag color="default">历史数据</Tag>
      </div>

      <Table
        rowKey="id"
        loading={loading}
        dataSource={items}
        scroll={{ x: 1200 }}
        locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无归档公告" /> }}
        pagination={{
          current: query.page || 1,
          pageSize: query.page_size || archivePageSize,
          total,
          showSizeChanger: false,
          onChange: (page) => fetchData({ ...query, page, page_size: archivePageSize }),
        }}
        columns={[
          {
            title: '公告',
            dataIndex: 'title',
            width: 420,
            render: (value: string, record: TenderArchive) => (
              <Space direction="vertical" size={2} className="archive-title-cell">
                <Button type="link" className="table-title-link" onClick={() => openDetail(record.id)}>
                  {value}
                </Button>
                <Typography.Text type="secondary">{record.source_name}</Typography.Text>
              </Space>
            ),
          },
          {
            title: '品类',
            dataIndex: 'business_category',
            width: 130,
            render: (value?: string) => <Tag color="volcano">{value || '其他机会'}</Tag>,
          },
          { title: '类型', dataIndex: 'announcement_type', width: 140 },
          { title: '地区', dataIndex: 'region_name', width: 120, render: (value?: string) => value || '-' },
          {
            title: '发布时间',
            dataIndex: 'publish_time',
            width: 150,
            render: (value?: string) => (value ? dayjs(value).format('YYYY-MM-DD') : '-'),
          },
          {
            title: '归档时间',
            dataIndex: 'archived_at',
            width: 170,
            render: (value: string) => dayjs(value).format('YYYY-MM-DD HH:mm'),
          },
          {
            title: '操作',
            fixed: 'right' as const,
            width: 150,
            render: (_: unknown, record: TenderArchive) => (
              <Space>
                <Button size="small" onClick={() => openDetail(record.id)}>
                  详情
                </Button>
                <Tooltip title="打开原公告">
                  <Button size="small" icon={<LinkOutlined />} href={record.source_url} target="_blank" rel="noreferrer" />
                </Tooltip>
              </Space>
            ),
          },
        ]}
      />

      <Drawer title={selected?.title || '归档公告详情'} width={880} open={!!selected} loading={detailLoading} onClose={() => setSelected(null)}>
        {selected ? (
          <Space direction="vertical" size={16} className="page-stack">
            <Descriptions bordered size="small" column={{ xs: 1, sm: 1, md: 2 }}>
              <Descriptions.Item label="来源">{selected.source_name}</Descriptions.Item>
              <Descriptions.Item label="公告类型">{selected.announcement_type}</Descriptions.Item>
              <Descriptions.Item label="业务品类">{selected.business_category || '其他机会'}</Descriptions.Item>
              <Descriptions.Item label="地区">{selected.region_name || '-'}</Descriptions.Item>
              <Descriptions.Item label="采购人">{selected.buyer_name || '-'}</Descriptions.Item>
              <Descriptions.Item label="代理机构">{selected.agency_name || '-'}</Descriptions.Item>
              <Descriptions.Item label="发布时间">
                {selected.publish_time ? dayjs(selected.publish_time).format('YYYY-MM-DD HH:mm') : '-'}
              </Descriptions.Item>
              <Descriptions.Item label="归档时间">{dayjs(selected.archived_at).format('YYYY-MM-DD HH:mm')}</Descriptions.Item>
              <Descriptions.Item label="原公告" span={2}>
                <a href={selected.source_url} target="_blank" rel="noreferrer">
                  {selected.source_url}
                </a>
              </Descriptions.Item>
            </Descriptions>

            <section className="notice-summary">
              <Typography.Text className="notice-block-title">正文摘要</Typography.Text>
              <Typography.Paragraph className="notice-summary-text">
                {selected.text_excerpt || '归档时未保留正文摘要'}
              </Typography.Paragraph>
            </section>

            <section className="notice-summary">
              <Typography.Text className="notice-block-title">归档附件</Typography.Text>
              {attachments.length ? (
                <List
                  size="small"
                  dataSource={attachments}
                  renderItem={(item) => (
                    <List.Item>
                      <Space direction="vertical" size={2}>
                        {item.source_url ? (
                          <a href={item.source_url} target="_blank" rel="noreferrer">
                            {item.file_name || item.source_url}
                          </a>
                        ) : (
                          <Typography.Text>{item.file_name || '附件'}</Typography.Text>
                        )}
                        <Typography.Text type="secondary">
                          {[item.file_type, item.status, item.storage_path].filter(Boolean).join(' / ') || '-'}
                        </Typography.Text>
                      </Space>
                    </List.Item>
                  )}
                />
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无附件记录" />
              )}
            </section>
          </Space>
        ) : null}
      </Drawer>
    </Space>
  );
}

function attachmentPayload(record: TenderArchive | null): ArchiveAttachment[] {
  const payload = record?.payload;
  if (!payload || typeof payload !== 'object' || !Array.isArray(payload.attachments)) {
    return [];
  }
  return payload.attachments.filter((item): item is ArchiveAttachment => item && typeof item === 'object');
}
