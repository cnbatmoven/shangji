import { useEffect, useMemo, useState } from 'react';
import {
  DownOutlined,
  LinkOutlined,
  LoginOutlined,
  PlusOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
  SearchOutlined,
  StarFilled,
  StarOutlined,
  SyncOutlined,
} from '@ant-design/icons';
import {
  Alert,
  Button,
  Descriptions,
  Divider,
  Drawer,
  Dropdown,
  Empty,
  Form,
  Input,
  List,
  Modal,
  Segmented,
  Select,
  Space,
  Spin,
  Tag,
  Timeline,
  Tooltip,
  Typography,
  message,
} from 'antd';
import type { MenuProps } from 'antd';
import dayjs from 'dayjs';
import {
  completeSourceAuthorization,
  createJob,
  createOpportunityFromTender,
  favoriteTender,
  getJob,
  getTender,
  listSources,
  listSourceUrlReviews,
  listTenders,
  runSourceNow,
  startSourceAuthorization,
  unfavoriteTender,
} from '../api/client';
import { todayCreatedAtRange } from '../dateRanges';
import {
  isAuthorizedAccountSource,
  sourceAuthStatusColor,
  sourceAuthStatusLabel,
  sourceLoginUrl,
  sourceVerificationUrl,
} from '../sourceAuthorization';
import { sourceTypeOptions } from '../sourceTypes';
import {
  categoryOptions,
  tenderCategoryDefinitions,
  uncategorizedCategory,
  type TenderCategoryDefinition,
  type TenderCategoryGroup,
  type TenderGroupingMode,
} from '../tenderCategoryConfig';
import { buildTenderWorkspaceCopy } from '../tenderWorkspace';
import type { CollectorRunResponse, Job, SearchBucket, SourceAuthorization, Tender, TenderDetail, TenderQuery, TenderSource } from '../types';
import { resolveNoticeLink, type NoticeLinkTarget } from '../utils/noticeLinks';

interface NoticeField {
  label: string;
  value: string;
}

interface NoticeFact {
  label: string;
  value?: string;
  wide?: boolean;
}

interface NoticeSection {
  heading: string;
  body: string;
}

const noticeFieldLabels = [
  '采购项目名称',
  '项目名称',
  '项目编号',
  '采购单位',
  '采购人',
  '招标人',
  '代理机构名称',
  '采购代理机构',
  '行政区域',
  '品目',
  '采购方式',
  '预算金额',
  '最高限价',
  '合同履行期限',
  '获取招标文件时间',
  '获取招标文件的地点',
  '招标文件售价',
  '提交投标文件截止时间',
  '递交截止时间',
  '响应文件提交',
  '开标时间',
  '开标地点',
  '项目联系人',
  '项目联系电话',
  '采购单位地址',
  '代理机构地址',
  '需求方',
  '报名截止时间',
  '主体要求',
  '筛选结果公布',
  '合作形式',
  '执行时间',
  '预算',
  '擅长业务',
  '所在地区',
  '行业经验',
  '平台经验',
  '成立时间',
  '注册资金',
];

const primaryNoticeLabels = [
  '项目编号',
  '采购项目名称',
  '项目名称',
  '采购方式',
  '预算金额',
  '最高限价',
  '采购单位',
  '采购人',
  '招标人',
  '代理机构名称',
  '采购代理机构',
  '合同履行期限',
  '获取招标文件时间',
  '获取招标文件的地点',
  '提交投标文件截止时间',
  '递交截止时间',
  '响应文件提交',
  '开标时间',
  '开标地点',
  '项目联系人',
  '项目联系电话',
];

const longNoticeLabels = new Set(['采购人', '采购单位', '代理机构名称', '采购代理机构', '合同履行期限', '响应文件提交']);
const lowValueHighlightTerms = new Set([
  '采购',
  '招标',
  '公告',
  '项目',
  '服务',
  '系统',
  '平台',
  '数据',
  '政府',
  '单位',
  '竞争性',
  '磋商',
  '询比',
  '公开',
]);
const maxSnippetLength = 180;
const maxNoticeSections = 8;
const maxParagraphsPerSection = 8;
const maxParagraphLength = 420;
const tenderPageSize = 1000;
const maxModulePreviewItems = 3;
const companyGroupTones = ['brand', 'media', 'content', 'event', 'design', 'digital', 'operations', 'other'];
const companyInitialGroupLimit = 60;
const companyGroupLimitStep = 60;
const majorCompanyMinTenderCount = 3;
const majorCompanyPattern = /集团|股份|有限公司|有限责任公司|控股|央企|国网|移动|联通|电信|银行|保险|石油|石化|烟草|机场|铁路|航空|能源|电网|高速|投资|建设|城投|交投/;

const delay = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms));

function escapeRegExp(value: string) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function stripHighlightTags(value: string) {
  return value.replace(/\[\[\/?hl\]\]/g, '');
}

function stripDisplayNoise(value?: string) {
  let text = (value || '').replace(/\u00a0/g, ' ');
  text = text.replace(/data:[^,\s]+;base64,[A-Za-z0-9+/=\s]{80,}/gi, ' ');
  text = text.replace(/(?:[A-Za-z0-9+/]{24,}={0,2}\s*){3,}/g, ' ');
  text = text.replace(/\b[A-Za-z0-9+/]{96,}={0,2}\b/g, ' ');
  return text.replace(/\s+/g, ' ').trim();
}

function cleanNoticeText(value?: string) {
  return stripDisplayNoise(value);
}

function clipDisplayText(value?: string, maxLength = maxSnippetLength) {
  const clean = stripDisplayNoise(stripHighlightTags(value || ''));
  return clean.length > maxLength ? `${clean.slice(0, maxLength).trim()}...` : clean;
}

function clipFieldValue(value: string) {
  return value.length > 110 ? `${value.slice(0, 110)}...` : value;
}

function clipFieldValueByLabel(label: string, value: string) {
  const maxLength = longNoticeLabels.has(label) ? 140 : 72;
  return value.length > maxLength ? `${value.slice(0, maxLength)}...` : value;
}

function findFirstSectionIndex(text: string) {
  const match = /(?:^|\s)(?:[一二三四五六七八九十]+[、.．]|第[一二三四五六七八九十]+[章节])\s*[^、。；;:：]{2,28}/.exec(text);
  return match?.index ?? -1;
}

function findNextFieldBoundary(text: string, startIndex: number, nextLabelIndex?: number) {
  const boundaryIndexes = [nextLabelIndex ?? text.length, startIndex + 220, text.length];
  const sectionPattern = /(?:^|\s)(?:[一二三四五六七八九十]+[、.．]|\d+(?:[、．]|\.(?!\d)))\s*[^、。；;:：]{1,40}/g;
  sectionPattern.lastIndex = startIndex;
  const sectionMatch = sectionPattern.exec(text);
  if (sectionMatch && sectionMatch.index > startIndex) {
    boundaryIndexes.push(sectionMatch.index);
  }
  return Math.min(...boundaryIndexes);
}

function normalizeFieldValue(label: string, value: string) {
  const cleaned = value
    .replace(/^[：:\s]+/, '')
    .replace(/^(公告信息|采购项目|项目信息)[：:\s]*/, '')
    .replace(/\s*(?:序号|包号|包名称|采购预算|预算金额[（(]元[）)]|是否专门面向中小企业).*$/, '')
    .replace(/\s+/g, ' ')
    .trim();
  return clipFieldValueByLabel(label, cleaned);
}

function isUsefulField(field: NoticeField) {
  if (!field.value || field.value.length < 2) {
    return false;
  }
  if (/^(?:[一二三四五六七八九十]+[、.．]|\d+[、.．])/.test(field.value)) {
    return false;
  }
  if (field.label === '预算' && /(包|序号|名称)/.test(field.value)) {
    return false;
  }
  return true;
}

function extractNoticeFields(text: string): NoticeField[] {
  const fieldPattern = new RegExp(primaryNoticeLabels.map(escapeRegExp).join('|'), 'g');
  const matches: Array<{ label: string; index: number; end: number }> = [];
  let match: RegExpExecArray | null;

  while ((match = fieldPattern.exec(text)) !== null) {
    matches.push({ label: match[0], index: match.index, end: match.index + match[0].length });
  }

  const seen = new Set<string>();
  return matches
    .map((item, index) => {
      const maxEnd = findNextFieldBoundary(text, item.end, matches[index + 1]?.index);
      const value = normalizeFieldValue(item.label, text.slice(item.end, maxEnd));
      return { label: item.label, value };
    })
    .filter((item) => {
      const key = `${item.label}:${item.value}`;
      const keep = isUsefulField(item) && !seen.has(key);
      if (keep) {
        seen.add(key);
      }
      return keep;
    })
    .slice(0, 14);
}

function splitSectionHeading(chunk: string): NoticeSection {
  const trimmed = chunk.trim();
  const preview = trimmed.slice(0, 120);
  const stops = [
    ' 项目编号',
    ' 项目名称',
    ' 采购项目',
    ' 预算金额',
    ' 采购需求',
    ' 提交投标文件截止时间',
    ' 递交截止时间',
    ' 开标时间',
    ' 时间：',
    ' 地点：',
    ' 1、',
    ' 1.',
    ' 1．',
    ' （一）',
    ' (一)',
  ];
  const stopIndex = stops
    .map((item) => preview.indexOf(item))
    .filter((index) => index > 4)
    .sort((a, b) => a - b)[0];
  const punctuationIndex = preview.search(/[。；;:：]/);
  const headingEnd =
    stopIndex ??
    (punctuationIndex > 4 ? punctuationIndex : Math.min(preview.length, 34));
  const heading = preview.slice(0, headingEnd).replace(/[：:\s]+$/, '').trim();
  const body = trimmed.slice(heading.length).replace(/^[：:\s]+/, '').trim();
  return { heading: heading || '公告正文', body };
}

function splitNoticeSections(text: string): NoticeSection[] {
  const chunks = text.split(/(?=[一二三四五六七八九十]+、)/g).map((item) => item.trim()).filter(Boolean);
  if (!chunks.length) {
    return [];
  }
  return chunks.map(splitSectionHeading).filter((item) => item.body || item.heading);
}

function formatSectionBody(body: string) {
  return cleanNoticeText(body)
    .replace(/\s+(?=\d+(?:[、．]|\.(?!\d)))/g, '\n')
    .replace(/\s+(?=[（(][一二三四五六七八九十\d]+[）)])/g, '\n')
    .replace(/\s+(?=[①②③④⑤⑥⑦⑧⑨⑩])/g, '\n')
    .split('\n')
    .map((item) => item.trim())
    .filter((item) => item && !isNoiseLine(item))
    .map((item) => clipDisplayText(item, maxParagraphLength));
}

function isNoiseLine(value: string) {
  const text = stripHighlightTags(value).trim();
  if (!text) {
    return true;
  }
  const hasChinese = /[\u4e00-\u9fa5]/.test(text);
  if (!hasChinese && text.length > 80) {
    return true;
  }
  return /^[A-Za-z0-9+/=_-]{60,}$/.test(text);
}

function parseStructuredNotice(text?: string) {
  const normalized = cleanNoticeText(text);
  const firstSectionIndex = findFirstSectionIndex(normalized);
  const summary = firstSectionIndex > 0 ? normalized.slice(0, firstSectionIndex).trim() : '';
  const sectionText = firstSectionIndex >= 0 ? normalized.slice(firstSectionIndex).trim() : normalized;
  const fieldSource = summary || normalized.slice(0, 1400);

  return {
    summary,
    fields: extractNoticeFields(fieldSource),
    sections: splitNoticeSections(sectionText),
    raw: normalized,
  };
}

function formatBudgetAmount(tender: TenderDetail) {
  if (!tender.budget_amount) {
    return undefined;
  }
  const numericValue = Number(String(tender.budget_amount).replace(/,/g, ''));
  if (Number.isFinite(numericValue)) {
    return `${numericValue.toLocaleString('zh-CN', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}${tender.currency === 'CNY' ? '元' : ` ${tender.currency}`}`;
  }
  return `${tender.budget_amount}${tender.currency === 'CNY' ? '元' : ` ${tender.currency}`}`;
}

function formatTenderTime(value?: string) {
  return value ? dayjs(value).format('YYYY-MM-DD HH:mm') : undefined;
}

function attachmentStatusTag(status?: string) {
  if (status === 'stored') return <Tag color="green">已归档</Tag>;
  if (status === 'failed') return <Tag color="red">归档失败</Tag>;
  if (status === 'skipped_unauthorized') return <Tag color="orange">未授权归档</Tag>;
  return <Tag>待归档</Tag>;
}

function renderHighlightText(value?: string) {
  if (!value) {
    return null;
  }
  const clean = stripDisplayNoise(value);
  if (!clean) {
    return null;
  }
  const parts = clean.split(/(\[\[hl\]\].*?\[\[\/hl\]\])/g).filter(Boolean);
  return (
    <>
      {parts.map((part, index) => {
        const match = /^\[\[hl\]\](.*)\[\[\/hl\]\]$/.exec(part);
        if (match) {
          if (isLowValueHighlight(match[1])) {
            return <span key={`${part}-${index}`}>{match[1]}</span>;
          }
          return (
            <mark className="search-highlight" key={`${part}-${index}`}>
              {match[1]}
            </mark>
          );
        }
        return <span key={`${part}-${index}`}>{part}</span>;
      })}
    </>
  );
}

function isLowValueHighlight(value: string) {
  const term = stripDisplayNoise(value).trim();
  return term.length <= 1 || lowValueHighlightTerms.has(term);
}

function highlightTerms(value?: string) {
  if (!value) {
    return [];
  }
  return Array.from(value.matchAll(/\[\[hl\]\](.*?)\[\[\/hl\]\]/g))
    .map((match) => stripDisplayNoise(match[1]))
    .filter(Boolean);
}

function hasMeaningfulHighlight(value?: string) {
  return highlightTerms(value).some((term) => !isLowValueHighlight(term));
}

function firstHighlight(record: Tender, fields: string[], meaningfulOnly = true) {
  for (const field of fields) {
    const value = record.highlight?.[field]?.[0];
    if (value && stripDisplayNoise(value) && (!meaningfulOnly || hasMeaningfulHighlight(value))) {
      return value;
    }
  }
  return undefined;
}

function renderSearchSnippet(record: Tender) {
  const directHighlight = firstHighlight(record, ['buyer_name', 'agency_name']);
  if (directHighlight) {
    return renderHighlightText(directHighlight);
  }
  const textHighlight = firstHighlight(record, ['normalized_text']);
  if (textHighlight) {
    const cleanLength = stripHighlightTags(stripDisplayNoise(textHighlight)).length;
    return cleanLength <= maxSnippetLength ? renderHighlightText(textHighlight) : clipDisplayText(textHighlight);
  }
  return (
    clipDisplayText(record.buyer_name || record.agency_name || record.normalized_text || record.raw_content) ||
    '未知采购人'
  );
}

function buildTenderCategoryGroups(records: Tender[]): TenderCategoryGroup[] {
  const groups = tenderCategoryDefinitions.map((definition) => ({ ...definition, items: [] as Tender[] }));
  const otherGroup: TenderCategoryGroup = { ...uncategorizedCategory, items: [] };
  const groupByTitle = new Map(groups.map((group) => [group.title, group]));

  records.forEach((record) => {
    const category = stripDisplayNoise(record.business_category || '').trim();
    const group = (category && groupByTitle.get(category)) || otherGroup;
    group.items.push(record);
  });

  return [...groups, otherGroup].filter((group) => group.items.length > 0);
}

function normalizeCompanyName(record: Tender) {
  const value = record.buyer_name || record.agency_name || record.source_name || '未知公司';
  return stripDisplayNoise(value).trim() || '未知公司';
}

function buildTenderCompanyGroups(records: Tender[]): TenderCategoryGroup[] {
  const grouped = new Map<string, Tender[]>();
  records.forEach((record) => {
    const name = normalizeCompanyName(record);
    const items = grouped.get(name);
    if (items) {
      items.push(record);
    } else {
      grouped.set(name, [record]);
    }
  });

  const majorGroups: TenderCategoryGroup[] = [];
  const regionalMinorGroups = new Map<string, Tender[]>();

  Array.from(grouped.entries()).forEach(([name, companyItems]) => {
    if (isMajorCompanyGroup(name, companyItems)) {
      majorGroups.push(createCompanyGroup(name, companyItems, `company-${name}`, majorGroups.length));
      return;
    }

    companyItems.forEach((record) => {
      const region = normalizeRegionName(record);
      const items = regionalMinorGroups.get(region);
      if (items) {
        items.push(record);
      } else {
        regionalMinorGroups.set(region, [record]);
      }
    });
  });

  const minorGroups = Array.from(regionalMinorGroups.entries()).map(([region, items], index) =>
    createRegionalMinorCompanyGroup(region, items, index),
  );

  return [...majorGroups, ...minorGroups]
    .sort((left, right) => right.items.length - left.items.length || left.title.localeCompare(right.title, 'zh-CN'));
}

function isMajorCompanyGroup(name: string, items: Tender[]) {
  return items.length >= majorCompanyMinTenderCount || majorCompanyPattern.test(name);
}

function createCompanyGroup(name: string, items: Tender[], key: string, index: number): TenderCategoryGroup {
  const regions = uniqueValues(items.map((item) => item.region_name)).slice(0, 3);
  const categories = uniqueValues(items.map((item) => item.business_category)).slice(0, 3);
  const summaryParts = [
    regions.length ? regions.join(' / ') : '地区未标注',
    categories.length ? categories.join(' / ') : '品类待识别',
  ];
  return {
    key,
    title: name,
    summary: summaryParts.join(' · '),
    keywords: [],
    tone: companyGroupTones[index % companyGroupTones.length],
    items: [...items].sort(compareTenderRecency),
  };
}

function createRegionalMinorCompanyGroup(region: string, items: Tender[], index: number): TenderCategoryGroup {
  const companies = uniqueValues(items.map(normalizeCompanyName));
  const categories = uniqueValues(items.map((item) => item.business_category)).slice(0, 3);
  const companyPreview = companies.slice(0, 3).join(' / ');
  const summaryParts = [
    companies.length ? `${companyPreview}${companies.length > 3 ? ` 等 ${companies.length} 家` : ''}` : '零散公司',
    categories.length ? categories.join(' / ') : '品类待识别',
  ];
  return {
    key: `region-minor-${region}`,
    title: `${region} · 其他公司`,
    summary: summaryParts.join(' · '),
    keywords: [],
    tone: companyGroupTones[(index + 3) % companyGroupTones.length],
    items: [...items].sort(compareTenderRecency),
  };
}

function normalizeRegionName(record: Tender) {
  return stripDisplayNoise(record.region_name || '').trim() || '未知地区';
}

function uniqueValues(values: Array<string | undefined>) {
  return Array.from(new Set(values.map((item) => stripDisplayNoise(item || '').trim()).filter(Boolean)));
}

function compareTenderRecency(left: Tender, right: Tender) {
  const leftTime = Date.parse(left.publish_time || left.created_at || '');
  const rightTime = Date.parse(right.publish_time || right.created_at || '');
  return (Number.isFinite(rightTime) ? rightTime : 0) - (Number.isFinite(leftTime) ? leftTime : 0);
}

function renderCompactTag(value?: string, color = 'volcano') {
  const label = value?.trim() || '-';
  return (
    <Tooltip title={label}>
      <Tag color={color} className="table-compact-tag">
        {label}
      </Tag>
    </Tooltip>
  );
}

function isConfirmedSourceUrl(tender: Tender) {
  return tender.source_url_review_status === 'valid' && tender.source_url_review_state === 'resolved';
}

function sourceReviewMeta(tender: Tender): { color: string; label: string; tooltip: string } {
  const status = tender.source_url_review_status || 'unreviewed';
  if (status === 'valid' && tender.source_url_review_state === 'resolved') {
    return { color: 'green', label: '源已确认', tooltip: '原公告链接已自动或人工复核为真实详情页' };
  }
  if (status === 'needs_render') {
    return { color: 'blue', label: '需渲染', tooltip: tender.source_url_review_reason || '普通 HTTP 只能拿到空壳页，需要浏览器渲染复核' };
  }
  if (status === 'needs_review') {
    return { color: 'orange', label: '待复核', tooltip: tender.source_url_review_reason || '页面证据与公告标题或项目编号不够匹配，需要人工复核' };
  }
  if (status === 'invalid_source_url') {
    return { color: 'red', label: '链接无效', tooltip: tender.source_url_review_reason || '原公告链接疑似首页、列表页、登录页或不可访问地址' };
  }
  return { color: 'default', label: '未校验', tooltip: '该公告已入库，但尚未进入源公告链接复核队列' };
}

function SourceReviewTag({ tender }: { tender: Tender }) {
  const meta = sourceReviewMeta(tender);
  return (
    <Tooltip title={meta.tooltip}>
      <Tag color={meta.color} className="table-compact-tag">
        {meta.label}
      </Tag>
    </Tooltip>
  );
}

function TenderModuleItem({
  tender,
  onOpenDetail,
  onToggleFavorite,
  favoriteUpdatingId,
  showSourceReviewStatus = false,
}: {
  tender: Tender;
  onOpenDetail: (id: string) => void;
  onToggleFavorite: (tender: Tender) => void;
  favoriteUpdatingId: string;
  showSourceReviewStatus?: boolean;
}) {
  return (
    <article className="tender-module-item">
      <div className="tender-module-main">
        <Button type="link" className="table-title-link tender-module-title" onClick={() => onOpenDetail(tender.id)}>
          <span className="tender-module-title-text">
            {renderHighlightText(firstHighlight(tender, ['title'])) || tender.title}
          </span>
        </Button>
        <Typography.Text type="secondary" className="search-snippet tender-module-snippet">
          {renderSearchSnippet(tender)}
        </Typography.Text>
        <Space size={[6, 6]} wrap className="tender-module-meta">
          {showSourceReviewStatus ? <SourceReviewTag tender={tender} /> : null}
          {renderCompactTag(tender.announcement_type)}
          <Typography.Text type="secondary">{tender.region_name || '未知地区'}</Typography.Text>
          <Typography.Text type="secondary">{tender.publish_time ? dayjs(tender.publish_time).format('YYYY-MM-DD') : '未标注发布时间'}</Typography.Text>
          {tender.bid_deadline ? (
            <Typography.Text type="secondary">截止 {dayjs(tender.bid_deadline).format('MM-DD HH:mm')}</Typography.Text>
          ) : null}
        </Space>
      </div>
      <div className="tender-module-actions">
        <Tooltip title={tender.is_favorite ? '取消收藏' : '收藏公告'}>
          <Button
            type="link"
            size="small"
            className={tender.is_favorite ? 'favorite-action favorite-action-active' : 'favorite-action'}
            icon={tender.is_favorite ? <StarFilled /> : <StarOutlined />}
            loading={favoriteUpdatingId === tender.id}
            aria-label={tender.is_favorite ? '取消收藏' : '收藏公告'}
            onClick={() => onToggleFavorite(tender)}
          />
        </Tooltip>
        <Button type="link" size="small" onClick={() => onOpenDetail(tender.id)}>
          详情
        </Button>
        <ExternalNoticeButton target={tender} />
      </div>
    </article>
  );
}

function TenderCategoryModule({
  group,
  onOpenDetail,
  onToggleFavorite,
  favoriteUpdatingId,
  showSourceReviewStatus = false,
  expanded,
  onToggle,
}: {
  group: TenderCategoryGroup;
  onOpenDetail: (id: string) => void;
  onToggleFavorite: (tender: Tender) => void;
  favoriteUpdatingId: string;
  showSourceReviewStatus?: boolean;
  expanded: boolean;
  onToggle: (key: string) => void;
}) {
  const visibleItems = expanded ? group.items : group.items.slice(0, maxModulePreviewItems);
  const hiddenCount = group.items.length - visibleItems.length;

  return (
    <section className={`category-module category-tone-${group.tone} ${expanded ? 'category-module-expanded' : ''}`}>
      <header className="category-module-head">
        <div className="category-module-title-group">
          <span className="category-module-dot" />
          <div>
            <Typography.Title level={4} className="category-module-title">
              {group.title}
            </Typography.Title>
            <Typography.Text type="secondary" className="category-module-summary">
              {group.summary}
            </Typography.Text>
          </div>
        </div>
        <Space size={8} className="category-module-actions">
          <Typography.Text className="category-module-count">{group.items.length}</Typography.Text>
          <Button type="link" size="small" onClick={() => onToggle(group.key)} aria-expanded={expanded}>
            {expanded ? '收起' : '展开'}
          </Button>
        </Space>
      </header>
      <div className="category-module-list">
        {visibleItems.map((item) => (
          <TenderModuleItem
            key={item.id}
            tender={item}
            onOpenDetail={onOpenDetail}
            onToggleFavorite={onToggleFavorite}
            favoriteUpdatingId={favoriteUpdatingId}
            showSourceReviewStatus={showSourceReviewStatus}
          />
        ))}
      </div>
      {group.items.length > maxModulePreviewItems ? (
        <div className="category-module-more">
          <Button type="link" size="small" onClick={() => onToggle(group.key)} aria-expanded={expanded}>
            {expanded ? '收起列表' : `展开全部 ${group.items.length} 条`}
          </Button>
          <Typography.Text type="secondary">
            {expanded ? `已展开 ${visibleItems.length} 条` : `已预览 ${visibleItems.length} 条，剩余 ${hiddenCount} 条`}
          </Typography.Text>
        </div>
      ) : null}
    </section>
  );
}

function TenderFlatList({
  items,
  total,
  onOpenDetail,
  onToggleFavorite,
  favoriteUpdatingId,
  showSourceReviewStatus = false,
}: {
  items: Tender[];
  total: number;
  onOpenDetail: (id: string) => void;
  onToggleFavorite: (tender: Tender) => void;
  favoriteUpdatingId: string;
  showSourceReviewStatus?: boolean;
}) {
  if (!items.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前筛选下暂无公告" />;
  }

  return (
    <div className="tender-flat-list">
      <div className="tender-flat-list-head">
        <Typography.Text strong>公告列表</Typography.Text>
        <Typography.Text type="secondary">
          已载入 {items.length} 条{total > items.length ? ` / 共 ${total} 条` : ''}
        </Typography.Text>
      </div>
      <div className="category-module-list">
        {items.map((item) => (
          <TenderModuleItem
            key={item.id}
            tender={item}
            onOpenDetail={onOpenDetail}
            onToggleFavorite={onToggleFavorite}
            favoriteUpdatingId={favoriteUpdatingId}
            showSourceReviewStatus={showSourceReviewStatus}
          />
        ))}
      </div>
    </div>
  );
}

function ExternalNoticeButton({
  target,
  showText = false,
  size = 'small',
  type = 'link',
}: {
  target: NoticeLinkTarget;
  showText?: boolean;
  size?: 'small' | 'middle' | 'large';
  type?: 'link' | 'default';
}) {
  const link = resolveNoticeLink(target);
  if (link.fallback && link.directUrl) {
    return (
      <Space size={showText ? 8 : 0}>
        <Tooltip title="打开采集到的原始地址；该来源详情页可能跳转失败">
          <Button
            type={type}
            size={size}
            icon={<LinkOutlined />}
            href={link.directUrl}
            target="_blank"
            rel="noreferrer"
          >
            {showText ? '原始公告' : null}
          </Button>
        </Tooltip>
        <Tooltip title={link.tooltip}>
          <Button
            type={showText ? 'default' : type}
            size={size}
            icon={<SearchOutlined />}
            href={link.url}
            target="_blank"
            rel="noreferrer"
          >
            {showText ? link.label : null}
          </Button>
        </Tooltip>
      </Space>
    );
  }
  return (
    <Tooltip title={link.tooltip}>
      <Button
        type={type}
        size={size}
        icon={link.fallback ? <SearchOutlined /> : <LinkOutlined />}
        href={link.url}
        target="_blank"
        rel="noreferrer"
      >
        {showText ? link.label : null}
      </Button>
    </Tooltip>
  );
}

function FacetGroup({
  title,
  buckets,
  selectedValue,
  onSelect,
}: {
  title: string;
  buckets?: SearchBucket[];
  selectedValue?: string;
  onSelect: (value: string) => void;
}) {
  if (!buckets?.length) {
    return null;
  }
  return (
    <Space size={[6, 6]} wrap>
      <Typography.Text type="secondary" className="search-facet-title">
        {title}
      </Typography.Text>
      {buckets.slice(0, 8).map((bucket) => (
        <Tag
          className={`search-facet-tag${selectedValue === bucket.key ? ' search-facet-tag-active' : ''}`}
          key={bucket.key}
          role="button"
          tabIndex={0}
          aria-pressed={selectedValue === bucket.key}
          onClick={() => onSelect(bucket.key)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' || event.key === ' ') {
              event.preventDefault();
              onSelect(bucket.key);
            }
          }}
        >
          {bucket.key}
          <Typography.Text type="secondary"> {bucket.count}</Typography.Text>
        </Tag>
      ))}
    </Space>
  );
}

function buildNoticeFacts(tender: TenderDetail, fields: NoticeField[]): NoticeFact[] {
  const fieldMap = new Map(fields.map((field) => [field.label, field.value]));
  const pick = (...labels: string[]) => labels.map((label) => fieldMap.get(label)).find(Boolean);
  const facts: NoticeFact[] = [
    { label: '公告类型', value: tender.announcement_type },
    { label: '项目编号', value: pick('项目编号') },
    { label: '采购方式', value: tender.procurement_method || pick('采购方式') },
    { label: '预算金额', value: formatBudgetAmount(tender) || pick('预算金额', '预算') },
    { label: '最高限价', value: pick('最高限价') },
    { label: '采购人', value: tender.buyer_name || pick('采购人', '采购单位', '招标人'), wide: true },
    { label: '代理机构', value: tender.agency_name || pick('采购代理机构', '代理机构名称'), wide: true },
    { label: '地区', value: tender.region_name },
    { label: '发布时间', value: formatTenderTime(tender.publish_time) },
    { label: '截止时间', value: formatTenderTime(tender.bid_deadline) || pick('提交投标文件截止时间', '递交截止时间') },
    { label: '合同履行期限', value: pick('合同履行期限'), wide: true },
    { label: '响应文件提交', value: pick('响应文件提交'), wide: true },
    { label: '开标时间', value: pick('开标时间') },
    { label: '开标地点', value: pick('开标地点'), wide: true },
    { label: '项目联系人', value: pick('项目联系人') },
    { label: '联系电话', value: pick('项目联系电话') },
  ];
  const seen = new Set<string>();
  return facts.filter((fact) => {
    const value = fact.value?.trim();
    const keep = value && value !== '-' && !seen.has(fact.label);
    if (keep) {
      seen.add(fact.label);
      fact.value = value;
    }
    return keep;
  });
}

function StructuredNotice({ tender }: { tender: TenderDetail }) {
  const parsed = useMemo(
    () => parseStructuredNotice(tender.normalized_text || tender.raw_content),
    [tender.normalized_text, tender.raw_content],
  );
  const facts = useMemo(() => buildNoticeFacts(tender, parsed.fields), [tender, parsed.fields]);
  const visibleSections = parsed.sections.slice(0, maxNoticeSections);
  const hiddenSectionCount = Math.max(parsed.sections.length - visibleSections.length, 0);

  if (!parsed.raw) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无正文" />;
  }

  return (
    <div className="notice-structured">
      {facts.length ? (
        <section className="notice-fact-panel">
          <Typography.Text className="notice-block-title">关键信息</Typography.Text>
          <div className="notice-fact-grid">
            {facts.map((field) => (
              <div className={`notice-fact ${field.wide ? 'notice-fact-wide' : ''}`} key={`${field.label}-${field.value}`}>
                <Typography.Text type="secondary" className="notice-fact-label">
                  {field.label}
                </Typography.Text>
                <Typography.Text className="notice-fact-value">{field.value}</Typography.Text>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {parsed.summary && !facts.some((item) => item.value && parsed.summary.includes(item.value)) ? (
        <section className="notice-summary">
          <Typography.Text className="notice-block-title">公告摘要</Typography.Text>
          <Typography.Paragraph className="notice-summary-text">{clipDisplayText(parsed.summary, 220)}</Typography.Paragraph>
        </section>
      ) : null}

      {parsed.sections.length ? (
        <div className="notice-section-list">
          <Typography.Text className="notice-block-title">正文结构</Typography.Text>
          {visibleSections.map((section, index) => {
            const paragraphs = formatSectionBody(section.body || section.heading);
            const visibleParagraphs = paragraphs.slice(0, maxParagraphsPerSection);
            const hiddenParagraphCount = Math.max(paragraphs.length - visibleParagraphs.length, 0);
            return (
              <section className="notice-section" key={`${section.heading}-${index}`}>
                <Typography.Title level={5} className="notice-section-title">
                  {section.heading}
                </Typography.Title>
                <div className="notice-section-body">
                  {visibleParagraphs.map((paragraph, paragraphIndex) => (
                    <Typography.Paragraph key={`${section.heading}-${paragraphIndex}`}>
                      {paragraph}
                    </Typography.Paragraph>
                  ))}
                  {hiddenParagraphCount ? (
                    <Typography.Text type="secondary" className="notice-omitted">
                      已省略 {hiddenParagraphCount} 段过长正文，可打开原始公告查看完整内容。
                    </Typography.Text>
                  ) : null}
                </div>
              </section>
            );
          })}
          {hiddenSectionCount ? (
            <Typography.Text type="secondary" className="notice-omitted">
              已省略 {hiddenSectionCount} 个后续章节，可打开原始公告查看完整内容。
            </Typography.Text>
          ) : null}
        </div>
      ) : (
        <Typography.Paragraph className="notice-text">{clipDisplayText(parsed.raw, 1200)}</Typography.Paragraph>
      )}
    </div>
  );
}

interface TendersPageProps {
  defaultFavoriteOnly?: boolean;
  favoriteView?: boolean;
  rawView?: boolean;
  preset?: 'today';
  initialQuery?: Partial<TenderQuery>;
  detailId?: string;
  onDetailChange?: (id?: string) => void;
}

function tenderQuerySignature(value: Partial<TenderQuery>) {
  return JSON.stringify({
    q: value.q || '',
    region_name: value.region_name || '',
    announcement_type: value.announcement_type || '',
    source_type: value.source_type || '',
    brand: value.brand || '',
    category: value.category || '',
    created_from: value.created_from || '',
    created_to: value.created_to || '',
    scope: value.scope || '',
    favorite_only: Boolean(value.favorite_only),
  });
}

function tenderFormFields(value: Partial<TenderQuery>): Partial<TenderQuery> {
  return {
    q: value.q,
    region_name: value.region_name,
    announcement_type: value.announcement_type,
    source_type: value.source_type,
    brand: value.brand,
    category: value.category,
  };
}

export default function TendersPage({
  defaultFavoriteOnly = false,
  favoriteView = false,
  rawView = false,
  preset,
  initialQuery: navigationQuery,
  detailId,
  onDetailChange,
}: TendersPageProps) {
  const [form] = Form.useForm<TenderQuery>();
  const pageScope = rawView ? 'raw' as const : 'all' as const;
  const initialQuery = useMemo(
    () => {
      const nextQuery = {
      page: 1,
      page_size: tenderPageSize,
      scope: pageScope,
      favorite_only: defaultFavoriteOnly,
      ...(preset === 'today' ? todayCreatedAtRange() : {}),
      ...(navigationQuery || {}),
      };
      if (rawView) {
        nextQuery.scope = 'raw';
      }
      return nextQuery;
    },
    [defaultFavoriteOnly, pageScope, preset, rawView, navigationQuery],
  );
  const [loading, setLoading] = useState(false);
  const [items, setItems] = useState<Tender[]>([]);
  const [total, setTotal] = useState(0);
  const [aggregations, setAggregations] = useState<Record<string, SearchBucket[]>>({});
  const [query, setQuery] = useState<TenderQuery>(initialQuery);
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [syncLoading, setSyncLoading] = useState(false);
  const [commercialSyncLoading, setCommercialSyncLoading] = useState(false);
  const [sourceOptionsLoading, setSourceOptionsLoading] = useState(false);
  const [authorizedSources, setAuthorizedSources] = useState<TenderSource[]>([]);
  const [authSource, setAuthSource] = useState<TenderSource | null>(null);
  const [authInfo, setAuthInfo] = useState<SourceAuthorization | null>(null);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authStartingSourceId, setAuthStartingSourceId] = useState('');
  const [authCompleting, setAuthCompleting] = useState(false);
  const [authorizedSyncSourceId, setAuthorizedSyncSourceId] = useState('');
  const [selectedTender, setSelectedTender] = useState<TenderDetail | null>(null);
  const [expandedCategoryKey, setExpandedCategoryKey] = useState<string | null>(null);
  const [favoriteUpdatingId, setFavoriteUpdatingId] = useState('');
  const [opportunityCreatingId, setOpportunityCreatingId] = useState('');
  const [reviewBackfillLoading, setReviewBackfillLoading] = useState(false);
  const [reviewSummary, setReviewSummary] = useState<Record<string, number>>({});
  const [groupMode, setGroupMode] = useState<TenderGroupingMode>('category');
  const [companyGroupLimit, setCompanyGroupLimit] = useState(companyInitialGroupLimit);
  const initialQuerySignature = useMemo(() => tenderQuerySignature(initialQuery), [initialQuery]);
  const categoryGroups = useMemo(() => buildTenderCategoryGroups(items), [items]);
  const companyGroups = useMemo(() => buildTenderCompanyGroups(items), [items]);
  const authRequiredCount = useMemo(
    () => authorizedSources.filter((source) => source.auth_status !== 'authorized').length,
    [authorizedSources],
  );
  const authorizationMenuItems = useMemo<MenuProps['items']>(() => {
    if (!authorizedSources.length) {
      return [
        {
          key: 'empty',
          disabled: true,
          label: '暂无需要登录授权的平台',
        },
      ];
    }
    return authorizedSources.map((source) => ({
      key: source.id,
      label: (
        <div className="authorized-source-menu-item">
          <span className="authorized-source-menu-name">{source.name}</span>
          <Tag color={sourceAuthStatusColor(source)} className="authorized-source-menu-tag">
            {sourceAuthStatusLabel(source)}
          </Tag>
          <Typography.Text type="secondary" className="authorized-source-menu-meta">
            {source.region || source.industry || '授权账号可见范围'}
          </Typography.Text>
        </div>
      ),
    }));
  }, [authorizedSources]);
  const visibleGroups =
    groupMode === 'category' ? categoryGroups : groupMode === 'company' ? companyGroups.slice(0, companyGroupLimit) : [];
  const hiddenCompanyGroupCount = groupMode === 'company' ? Math.max(companyGroups.length - visibleGroups.length, 0) : 0;
  const isTodayPreset = Boolean(query.created_from && query.created_to);
  const workspaceCopy = buildTenderWorkspaceCopy({
    favoriteView,
    rawView,
    isTodayPreset,
    groupMode,
    loaded: items.length,
    total,
    groupCount: groupMode === 'category' ? categoryGroups.length : groupMode === 'company' ? companyGroups.length : 0,
  });
  const activeFacetItems = [
    { field: 'created_from' as const, label: '入库时间', value: isTodayPreset ? '今日入库' : undefined },
    { field: 'region_name' as const, label: '地区', value: query.region_name },
    { field: 'announcement_type' as const, label: '类型', value: query.announcement_type },
    { field: 'category' as const, label: '品类', value: query.category },
    { field: 'q' as const, label: '关键词', value: query.q },
    { field: 'source_type' as const, label: '来源', value: query.source_type },
    { field: 'brand' as const, label: '品牌', value: query.brand },
  ].filter((item) => item.value);

  const toggleCategory = (key: string) => {
    setExpandedCategoryKey((current) => (current === key ? null : key));
  };

  const fetchData = async (nextQuery = query) => {
    setLoading(true);
    try {
      const data = await listTenders(nextQuery);
      setItems(data.items);
      setTotal(data.total);
      setAggregations(data.aggregations || {});
      setQuery(nextQuery);
      setExpandedCategoryKey(null);
      if (rawView) {
        fetchReviewSummary();
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载商机失败');
    } finally {
      setLoading(false);
    }
  };

  const fetchReviewSummary = async () => {
    if (!rawView) {
      return;
    }
    try {
      const result = await listSourceUrlReviews({ limit: 1 });
      setReviewSummary(result.summary || {});
    } catch {
      setReviewSummary({});
    }
  };

  const fetchAuthorizationSources = async () => {
    setSourceOptionsLoading(true);
    try {
      const sources = await listSources();
      setAuthorizedSources(
        sources
          .filter(isAuthorizedAccountSource)
          .sort(
            (left, right) =>
              Number(right.auth_status !== 'authorized') - Number(left.auth_status !== 'authorized') ||
              left.name.localeCompare(right.name, 'zh-CN'),
          ),
      );
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载授权平台失败');
    } finally {
      setSourceOptionsLoading(false);
    }
  };

  useEffect(() => {
    form.setFieldsValue(tenderFormFields(initialQuery));
    fetchData(initialQuery);
  }, [initialQuerySignature]);

  useEffect(() => {
    fetchAuthorizationSources();
  }, []);

  useEffect(() => {
    fetchReviewSummary();
  }, [rawView]);

  const applyAggregation = (field: keyof TenderQuery, value: string) => {
    const nextValue = query[field] === value ? undefined : value;
    const nextQuery = { ...query, [field]: nextValue, page: 1, page_size: tenderPageSize };
    form.setFieldsValue({ [field]: nextValue } as Partial<TenderQuery>);
    fetchData(nextQuery);
  };

  const clearAllFilters = () => {
    const nextQuery: TenderQuery = { ...initialQuery };
    form.resetFields(['q', 'region_name', 'announcement_type', 'source_type', 'brand', 'category']);
    fetchData(nextQuery);
  };

  const toggleFavoriteOnly = () => {
    fetchData({ ...query, favorite_only: !query.favorite_only, page: 1, page_size: tenderPageSize });
  };

  const toggleTodayOnly = () => {
    fetchData({
      ...query,
      ...(isTodayPreset
        ? { created_from: undefined, created_to: undefined }
        : todayCreatedAtRange()),
      page: 1,
      page_size: tenderPageSize,
    });
  };

  const runUnreviewedBackfill = async () => {
    setReviewBackfillLoading(true);
    try {
      const limit = Math.max(1, Math.min(reviewSummary.unreviewed || 100, 100));
      const job = await createJob({
        kind: 'source_url_review',
        limit,
        pages: 1,
        params: { render_js: false },
      });
      message.success(`源链接复核任务已创建，批量 ${limit} 条，任务 ${job.id.slice(0, 8)}`);
      await Promise.all([fetchData({ ...query, page: 1, page_size: tenderPageSize }), fetchReviewSummary()]);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '源链接复核 backfill 失败');
    } finally {
      setReviewBackfillLoading(false);
    }
  };

  const toggleFavorite = async (tender: Tender) => {
    setFavoriteUpdatingId(tender.id);
    try {
      const updated = tender.is_favorite ? await unfavoriteTender(tender.id) : await favoriteTender(tender.id);
      setItems((current) =>
        current
          .map((item) => (item.id === updated.id ? { ...item, is_favorite: updated.is_favorite } : item))
          .filter((item) => !query.favorite_only || item.is_favorite),
      );
      setSelectedTender((current) =>
        current?.id === updated.id
          ? { ...current, ...updated, attachments: current.attachments, events: current.events }
          : current,
      );
      if (query.favorite_only && !updated.is_favorite) {
        setTotal((current) => Math.max(current - 1, 0));
      }
      message.success(updated.is_favorite ? '已收藏公告' : '已取消收藏');
    } catch (error) {
      message.error(error instanceof Error ? error.message : '更新收藏状态失败');
    } finally {
      setFavoriteUpdatingId('');
    }
  };

  const createOpportunity = async (tender: Tender) => {
    if (rawView && !isConfirmedSourceUrl(tender)) {
      message.warning('该公告的原公告链接尚未确认，请先完成源链接复核后再加入商机');
      return;
    }
    setOpportunityCreatingId(tender.id);
    try {
      await createOpportunityFromTender(tender.id, {
        status: 'followed',
        is_favorite: true,
        reminder_channels: ['wecom', 'email'],
      });
      message.success('已加入商机跟进');
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加入商机失败');
    } finally {
      setOpportunityCreatingId('');
    }
  };

  const openDetail = async (id: string, syncNavigation = true) => {
    if (syncNavigation && onDetailChange) {
      onDetailChange(id);
      return;
    }
    setDetailOpen(true);
    setDetailLoading(true);
    try {
      setSelectedTender(await getTender(id));
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载公告详情失败');
    } finally {
      setDetailLoading(false);
    }
  };

  const closeDetail = () => {
    setDetailOpen(false);
    setSelectedTender(null);
    onDetailChange?.(undefined);
  };

  useEffect(() => {
    if (detailId) {
      openDetail(detailId, false);
      return;
    }
    setDetailOpen(false);
    setSelectedTender(null);
  }, [detailId]);

  const waitForCollectorJob = async (job: Job): Promise<Job> => {
    let current = job;
    for (let index = 0; index < 120; index += 1) {
      if (['success', 'partial_failed', 'failed'].includes(current.status)) {
        return current;
      }
      await delay(1500);
      current = await getJob(job.id);
    }
    throw new Error('采集任务仍在运行，请稍后刷新查看结果');
  };

  const collectorResultFromJob = (job: Job): CollectorRunResponse => {
    if (job.status === 'failed') {
      throw new Error(job.error || '采集任务失败');
    }
    const result = job.result as CollectorRunResponse | undefined;
    if (!result?.items) {
      throw new Error('采集任务没有返回结果');
    }
    return result;
  };

  const syncPublicSources = async () => {
    setSyncLoading(true);
    try {
      const job = await createJob({ kind: 'collector', source: 'public', limit: 20, pages: 1 });
      message.info('公开源采集任务已创建，正在后台同步');
      const result = collectorResultFromJob(await waitForCollectorJob(job));
      const failed = result.items.filter((item) => item.error);
      const updatedText = result.total_updated ? `，更新 ${result.total_updated} 条` : '';
      const skippedText = result.total_skipped ? `，过滤 ${result.total_skipped} 条` : '';
      if (failed.length) {
        message.warning(`同步完成，新增 ${result.total_ingested} 条${updatedText}${skippedText}，${failed.length} 个来源失败`);
      } else {
        message.success(`公开源同步完成，新增 ${result.total_ingested} 条${updatedText}${skippedText}`);
      }
      await fetchData({ ...query, page: 1 });
    } catch (error) {
      message.error(error instanceof Error ? error.message : '同步公开源失败');
    } finally {
      setSyncLoading(false);
    }
  };

  const syncCommercialVisibleSources = async () => {
    setCommercialSyncLoading(true);
    try {
      const job = await createJob({ kind: 'collector', source: 'commercial_visible', limit: 20, pages: 1 });
      message.info('商业可见采集任务已创建，正在后台同步');
      const result = collectorResultFromJob(await waitForCollectorJob(job));
      const failed = result.items.filter((item) => item.error);
      const updatedText = result.total_updated ? `，更新 ${result.total_updated} 条` : '';
      const skippedText = result.total_skipped ? `，过滤 ${result.total_skipped} 条` : '';
      if (failed.length) {
        message.warning(`同步完成，新增 ${result.total_ingested} 条${updatedText}${skippedText}，${failed.length} 个商业来源失败`);
      } else {
        message.success(`商业可见商机同步完成，新增 ${result.total_ingested} 条${updatedText}${skippedText}`);
      }
      await fetchData({ ...query, page: 1 });
    } catch (error) {
      message.error(error instanceof Error ? error.message : '同步商业可见来源失败');
    } finally {
      setCommercialSyncLoading(false);
    }
  };

  const syncAuthorizedSource = async (source: TenderSource) => {
    setAuthorizedSyncSourceId(source.id);
    try {
      const result = await runSourceNow(source.id, 20, 1);
      const item = result.items[0];
      if (item?.error) {
        message.warning(item.error);
      } else {
        const updatedText = result.total_updated ? `，更新 ${result.total_updated} 条` : '';
        const skippedText = result.total_skipped ? `，过滤 ${result.total_skipped} 条` : '';
        message.success(`${source.name} 同步完成，新增 ${result.total_ingested} 条${updatedText}${skippedText}`);
      }
      await Promise.all([fetchAuthorizationSources(), fetchData({ ...query, page: 1, page_size: tenderPageSize })]);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '同步授权数据源失败');
    } finally {
      setAuthorizedSyncSourceId('');
    }
  };

  const openAuthorizedSource = async (source: TenderSource) => {
    setAuthSource(source);
    setAuthInfo(null);
    setAuthModalOpen(true);
    setAuthStartingSourceId(source.id);
    try {
      const info = await startSourceAuthorization(source.id, {
        authorized_by: source.owner,
        verification_url: sourceVerificationUrl(source),
      });
      setAuthInfo(info);
      if (info.hosted_browser_started) {
        message.success('已启动托管登录窗口，请完成登录后回到此处确认');
      } else {
        message.info('请先打开登录入口，登录完成后点击“我已完成登录”');
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : '启动授权登录失败');
    } finally {
      setAuthStartingSourceId('');
    }
  };

  const completeAuthorizedSource = async () => {
    if (!authSource) {
      return;
    }
    const source = authSource;
    setAuthCompleting(true);
    try {
      const info = await completeSourceAuthorization(source.id, {
        authorized_by: source.owner,
        verification_url: sourceVerificationUrl(source),
        expires_in_hours: 168,
      });
      setAuthInfo(info);
      await fetchAuthorizationSources();
      setAuthModalOpen(false);
      setAuthSource(null);
      message.success(`${source.name} 授权状态已更新`);
      Modal.confirm({
        title: '是否立即同步数据源？',
        content: `${source.name} 已完成授权，可以马上同步该账号可见的公告数据。`,
        okText: '立即同步',
        cancelText: '稍后再说',
        onOk: () => syncAuthorizedSource(source),
      });
    } catch (error) {
      message.error(error instanceof Error ? error.message : '确认授权失败');
    } finally {
      setAuthCompleting(false);
    }
  };

  const closeAuthModal = () => {
    setAuthModalOpen(false);
    setAuthSource(null);
    setAuthInfo(null);
  };

  return (
    <Space direction="vertical" size={16} className="page-stack">
      {rawView ? (
        <Alert
          type="warning"
          showIcon
          message="全部入库视图包含未确认数据"
          description="这里展示所有已入库公告，包括未校验、待复核、需浏览器渲染和无效链接记录；只有“源已确认”的公告才会进入默认商机库。"
        />
      ) : null}
      <Form
        form={form}
        layout="inline"
        className="filter-bar"
        onFinish={(values) =>
          fetchData({
            ...values,
            created_from: query.created_from,
            created_to: query.created_to,
            scope: pageScope,
            favorite_only: defaultFavoriteOnly || query.favorite_only,
            page: 1,
            page_size: tenderPageSize,
          })
        }
      >
        <Form.Item name="q" className="filter-item filter-search">
          <Input prefix={<SearchOutlined />} placeholder="项目、采购人、关键词" allowClear />
        </Form.Item>
        <Form.Item name="region_name" className="filter-item filter-field">
          <Input placeholder="地区" allowClear />
        </Form.Item>
        <Form.Item name="announcement_type" className="filter-item filter-field">
          <Select
            placeholder="公告类型"
            allowClear
            style={{ width: '100%' }}
            options={[
              { value: '招标公告', label: '招标公告' },
              { value: '采购公告', label: '采购公告' },
              { value: '变更公告', label: '变更公告' },
              { value: '中标公告', label: '中标公告' },
              { value: '商机需求', label: '商机需求' },
            ]}
          />
        </Form.Item>
        <Form.Item name="source_type" className="filter-item filter-field">
          <Select
            placeholder="来源块"
            allowClear
            style={{ width: '100%' }}
            options={sourceTypeOptions.map((item) => ({
              value: item.value,
              label: item.label,
            }))}
          />
        </Form.Item>
        <Form.Item name="brand" className="filter-item filter-field">
          <Input placeholder="品牌/厂商" allowClear />
        </Form.Item>
        <Form.Item name="category" className="filter-item filter-field">
          <Select
            placeholder="品类/业务标签"
            allowClear
            showSearch
            style={{ width: '100%' }}
            optionFilterProp="label"
            options={categoryOptions}
          />
        </Form.Item>
        <Form.Item className="filter-actions">
          <Space>
            <Button type="primary" htmlType="submit" icon={<SearchOutlined />}>
              查询
            </Button>
            <Button icon={<SyncOutlined />} loading={syncLoading} onClick={syncPublicSources}>
              同步公开源
            </Button>
            <Button icon={<SyncOutlined />} loading={commercialSyncLoading} onClick={syncCommercialVisibleSources}>
              同步商业可见
            </Button>
            {rawView ? (
              <Button
                icon={<SafetyCertificateOutlined />}
                loading={reviewBackfillLoading}
                onClick={runUnreviewedBackfill}
              >
                复核未校验{reviewSummary.unreviewed ? ` ${reviewSummary.unreviewed}` : ''}
              </Button>
            ) : null}
            <Dropdown
              trigger={['click']}
              menu={{
                items: authorizationMenuItems,
                onClick: ({ key }) => {
                  if (key === 'empty') {
                    return;
                  }
                  const source = authorizedSources.find((item) => item.id === key);
                  if (!source) {
                    return;
                  }
                  if (source.auth_status === 'authorized') {
                    Modal.confirm({
                      title: '该平台已授权',
                      content: `是否立即同步 ${source.name} 的账号可见公告？`,
                      okText: '立即同步',
                      cancelText: '稍后再说',
                      onOk: () => syncAuthorizedSource(source),
                    });
                    return;
                  }
                  openAuthorizedSource(source);
                },
              }}
            >
              <Button
                icon={<LoginOutlined />}
                loading={sourceOptionsLoading || Boolean(authStartingSourceId) || Boolean(authorizedSyncSourceId)}
                onClick={() => {
                  if (!authorizedSources.length && !sourceOptionsLoading) {
                    fetchAuthorizationSources();
                  }
                }}
              >
                授权同步{authRequiredCount ? ` ${authRequiredCount}` : ''}
                <DownOutlined />
              </Button>
            </Dropdown>
            {!favoriteView ? (
              <Button
                icon={query.favorite_only ? <StarFilled /> : <StarOutlined />}
                type={query.favorite_only ? 'primary' : 'default'}
                onClick={toggleFavoriteOnly}
              >
                只看收藏
              </Button>
            ) : null}
            <Button type={isTodayPreset ? 'primary' : 'default'} onClick={toggleTodayOnly}>
              今日入库
            </Button>
            <Button icon={<ReloadOutlined />} onClick={() => fetchData({ ...query, page: 1, page_size: tenderPageSize })} />
          </Space>
        </Form.Item>
      </Form>

      {Object.values(aggregations).some((buckets) => buckets.length > 0) ? (
        <div className="search-facets">
          {activeFacetItems.length ? (
            <div className="search-active-filters">
              <Typography.Text type="secondary">已筛选</Typography.Text>
              <Space size={[6, 6]} wrap>
                {activeFacetItems.map((item) => (
                  <Tag
                    key={`${item.field}-${item.value}`}
                    closable
                    onClose={(event) => {
                      event.preventDefault();
                      if (item.field === 'created_from') {
                        fetchData({ ...query, created_from: undefined, created_to: undefined, page: 1, page_size: tenderPageSize });
                        return;
                      }
                      applyAggregation(item.field, item.value || '');
                    }}
                  >
                    {item.label}: {item.value}
                  </Tag>
                ))}
              </Space>
              <Button size="small" type="link" onClick={clearAllFilters}>
                清空筛选
              </Button>
            </div>
          ) : null}
          <FacetGroup
            title="地区"
            buckets={aggregations.region_name}
            selectedValue={query.region_name}
            onSelect={(value) => applyAggregation('region_name', value)}
          />
          <FacetGroup
            title="类型"
            buckets={aggregations.announcement_type}
            selectedValue={query.announcement_type}
            onSelect={(value) => applyAggregation('announcement_type', value)}
          />
          <FacetGroup
            title="品类"
            buckets={aggregations.business_category || aggregations.industry_tags}
            selectedValue={query.category}
            onSelect={(value) => applyAggregation('category', value)}
          />
          <FacetGroup
            title="关键词"
            buckets={aggregations.keywords}
            selectedValue={query.q}
            onSelect={(value) => applyAggregation('q', value)}
          />
        </div>
      ) : null}

      <section className="category-workspace" data-testid="tender-workspace">
        <header className="category-workspace-head">
          <div>
            <Typography.Title level={3} className="category-workspace-title" data-testid="tender-workspace-title">
              {workspaceCopy.title}
            </Typography.Title>
            <Typography.Text type="secondary" data-testid="tender-workspace-summary">
              {workspaceCopy.summary}
            </Typography.Text>
          </div>
          <Space className="category-workspace-actions">
            <Tag color={rawView ? 'orange' : favoriteView ? 'gold' : isTodayPreset ? 'cyan' : 'blue'}>
              {workspaceCopy.tag}
            </Tag>
            {rawView ? (
              <>
                <Tag color="green">已确认 {reviewSummary.valid || 0}</Tag>
                <Tag color="default">未校验 {reviewSummary.unreviewed || 0}</Tag>
                <Tag color="blue">需渲染 {reviewSummary.needs_render || 0}</Tag>
                <Tag color="orange">待复核 {reviewSummary.needs_review || 0}</Tag>
                <Tag color="red">无效 {reviewSummary.invalid_source_url || 0}</Tag>
              </>
            ) : null}
            <Segmented
              value={groupMode}
              options={[
                { label: '按品类', value: 'category' },
                { label: '按品牌/公司', value: 'company' },
                { label: '列表', value: 'list' },
              ]}
              onChange={(value) => {
                setGroupMode(value as TenderGroupingMode);
                setExpandedCategoryKey(null);
                setCompanyGroupLimit(companyInitialGroupLimit);
              }}
            />
          </Space>
        </header>

        {loading ? (
          <div className="category-loading">
            <Spin />
          </div>
        ) : groupMode === 'list' ? (
          <TenderFlatList
            items={items}
            total={total}
            onOpenDetail={openDetail}
            onToggleFavorite={toggleFavorite}
            favoriteUpdatingId={favoriteUpdatingId}
            showSourceReviewStatus={rawView}
          />
        ) : visibleGroups.length ? (
          <>
            <div className="category-board">
              {visibleGroups.map((group) => (
                <TenderCategoryModule
                  key={group.key}
                  group={group}
                  onOpenDetail={openDetail}
                  onToggleFavorite={toggleFavorite}
                  favoriteUpdatingId={favoriteUpdatingId}
                  showSourceReviewStatus={rawView}
                  expanded={expandedCategoryKey === group.key}
                  onToggle={toggleCategory}
                />
              ))}
            </div>
            {hiddenCompanyGroupCount ? (
              <div className="category-module-more category-group-more">
                <Button
                  type="link"
                  size="small"
                  onClick={() => setCompanyGroupLimit((current) => current + companyGroupLimitStep)}
                >
                  显示更多公司
                </Button>
                <Typography.Text type="secondary">
                  已显示 {visibleGroups.length} 个，剩余 {hiddenCompanyGroupCount} 个
                </Typography.Text>
              </div>
            ) : null}
          </>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={favoriteView ? '当前筛选下暂无收藏公告' : '当前筛选下暂无公告'} />
        )}
      </section>

      <Modal
        title={authSource ? `${authSource.name} 授权登录` : '授权登录'}
        open={authModalOpen}
        onCancel={closeAuthModal}
        width={640}
        footer={[
          <Button key="cancel" onClick={closeAuthModal}>
            稍后处理
          </Button>,
          <Button
            key="login"
            icon={<LoginOutlined />}
            disabled={!authSource && !authInfo?.login_url}
            onClick={() => {
              const loginUrl = authInfo?.login_url || (authSource ? sourceLoginUrl(authSource) : '');
              if (loginUrl) {
                window.open(loginUrl, '_blank', 'noopener,noreferrer');
              }
            }}
          >
            打开登录入口
          </Button>,
          <Button
            key="complete"
            type="primary"
            loading={authCompleting}
            disabled={!authSource || Boolean(authStartingSourceId)}
            onClick={completeAuthorizedSource}
          >
            我已完成登录
          </Button>,
        ]}
      >
        {authSource ? (
          <Space direction="vertical" size={14} className="page-stack">
            <Alert
              type="info"
              showIcon
              message="需要使用已授权账号登录后才能同步该平台可见的公告。"
              description="登录完成后回到这里点击“我已完成登录”，系统会记录授权状态，并询问是否立即同步这个数据源。"
            />
            <Descriptions bordered size="small" column={1}>
              <Descriptions.Item label="授权状态">
                <Tag color={sourceAuthStatusColor({ ...authSource, auth_status: authInfo?.auth_status || authSource.auth_status })}>
                  {sourceAuthStatusLabel({ ...authSource, auth_status: authInfo?.auth_status || authSource.auth_status })}
                </Tag>
              </Descriptions.Item>
              <Descriptions.Item label="登录入口">
                {authInfo?.login_url || sourceLoginUrl(authSource) ? (
                  <Typography.Link
                    href={authInfo?.login_url || sourceLoginUrl(authSource)}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {authInfo?.login_url || sourceLoginUrl(authSource)}
                  </Typography.Link>
                ) : (
                  '-'
                )}
              </Descriptions.Item>
              <Descriptions.Item label="授权后公告页">
                {authInfo?.verification_url || sourceVerificationUrl(authSource) ? (
                  <Typography.Link
                    href={authInfo?.verification_url || sourceVerificationUrl(authSource)}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {authInfo?.verification_url || sourceVerificationUrl(authSource)}
                  </Typography.Link>
                ) : (
                  '-'
                )}
              </Descriptions.Item>
              <Descriptions.Item label="授权人">{authInfo?.authorized_by || authSource.owner || '-'}</Descriptions.Item>
              <Descriptions.Item label="有效期">
                {authInfo?.expires_at ? dayjs(authInfo.expires_at).format('YYYY-MM-DD HH:mm') : '完成授权后生成'}
              </Descriptions.Item>
              <Descriptions.Item label="说明">{authInfo?.message || authSource.auth_basis || '等待登录授权'}</Descriptions.Item>
            </Descriptions>
          </Space>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} />
        )}
      </Modal>

      <Drawer
        title={selectedTender?.title || '公告详情'}
        width={960}
        open={detailOpen}
        loading={detailLoading}
        onClose={closeDetail}
        extra={
          selectedTender ? (
            <Space>
              <Button
                icon={<PlusOutlined />}
                loading={opportunityCreatingId === selectedTender.id}
                disabled={rawView && !isConfirmedSourceUrl(selectedTender)}
                onClick={() => createOpportunity(selectedTender)}
              >
                加入商机
              </Button>
              <Button
                icon={selectedTender.is_favorite ? <StarFilled /> : <StarOutlined />}
                loading={favoriteUpdatingId === selectedTender.id}
                onClick={() => toggleFavorite(selectedTender)}
              >
                {selectedTender.is_favorite ? '取消收藏' : '收藏公告'}
              </Button>
              <ExternalNoticeButton target={selectedTender} showText size="middle" type="default" />
            </Space>
          ) : null
        }
      >
        {selectedTender ? (
          <Space direction="vertical" size={18} className="detail-stack">
            {rawView && !isConfirmedSourceUrl(selectedTender) ? (
              <Alert
                type="warning"
                showIcon
                message="该公告仍处于入库复核区"
                description="原公告链接尚未确认为真实详情页，可以查看内容和证据，但暂不建议加入正式商机跟进。"
              />
            ) : null}
            <Typography.Text type="secondary">
              所有结构化信息仅供内部筛选，正式投标以原始公告和招标文件为准。
            </Typography.Text>
            <Descriptions bordered size="small" column={{ xs: 1, sm: 1, md: 2 }} className="detail-descriptions">
              <Descriptions.Item label="公告类型">{selectedTender.announcement_type}</Descriptions.Item>
              <Descriptions.Item label="采购方式">{selectedTender.procurement_method || '-'}</Descriptions.Item>
              <Descriptions.Item label="业务品类">
                <Tooltip title={selectedTender.category_reason || '后端分类结果'}>
                  <Tag color="volcano">{selectedTender.business_category || '其他机会'}</Tag>
                </Tooltip>
                {selectedTender.category_confidence ? (
                  <Typography.Text type="secondary">
                    {` 置信度 ${Math.round(selectedTender.category_confidence * 100)}%`}
                  </Typography.Text>
                ) : null}
              </Descriptions.Item>
              <Descriptions.Item label="分类来源">{selectedTender.category_source || '-'}</Descriptions.Item>
              {rawView ? (
                <Descriptions.Item label="源链接状态">
                  <SourceReviewTag tender={selectedTender} />
                  {selectedTender.source_url_review_reason ? (
                    <Typography.Text type="secondary"> {selectedTender.source_url_review_reason}</Typography.Text>
                  ) : null}
                </Descriptions.Item>
              ) : null}
              <Descriptions.Item label="采购人">{selectedTender.buyer_name || '-'}</Descriptions.Item>
              <Descriptions.Item label="代理机构">{selectedTender.agency_name || '-'}</Descriptions.Item>
              <Descriptions.Item label="地区">{selectedTender.region_name || '-'}</Descriptions.Item>
              <Descriptions.Item label="预算">
                {formatBudgetAmount(selectedTender) || '-'}
              </Descriptions.Item>
              <Descriptions.Item label="发布时间">
                {selectedTender.publish_time ? dayjs(selectedTender.publish_time).format('YYYY-MM-DD HH:mm') : '-'}
              </Descriptions.Item>
              <Descriptions.Item label="截止时间">
                {selectedTender.bid_deadline ? dayjs(selectedTender.bid_deadline).format('YYYY-MM-DD HH:mm') : '-'}
              </Descriptions.Item>
              <Descriptions.Item label="行业标签" span={2}>
                <Space size={[4, 4]} wrap>
                  {selectedTender.industry_tags?.length
                    ? selectedTender.industry_tags.map((item) => <Tag key={item}>{item}</Tag>)
                    : '-'}
                </Space>
              </Descriptions.Item>
              <Descriptions.Item label="命中关键词" span={2}>
                <Space size={[4, 4]} wrap>
                  {selectedTender.keywords?.length
                    ? selectedTender.keywords.map((item) => <Tag key={item}>{item}</Tag>)
                    : '-'}
                </Space>
              </Descriptions.Item>
            </Descriptions>

            <Divider orientation="left">公告正文</Divider>
            <StructuredNotice tender={selectedTender} />

            <Divider orientation="left">附件</Divider>
            {selectedTender.attachments.length ? (
              <List
                size="small"
                dataSource={selectedTender.attachments}
                renderItem={(item) => (
                  <List.Item>
                    <Space direction="vertical" size={2} className="page-stack">
                      <Space size={[6, 6]} wrap>
                        <a href={item.source_url} target="_blank" rel="noreferrer">
                          {item.file_name || item.source_url}
                        </a>
                        {attachmentStatusTag(item.status)}
                        <Typography.Text type="secondary">{item.file_type || '附件'}</Typography.Text>
                      </Space>
                      {item.storage_path ? (
                        <Typography.Text type="secondary">MinIO: {item.storage_path}</Typography.Text>
                      ) : null}
                      {item.error_message ? (
                        <Typography.Text type="danger">{item.error_message}</Typography.Text>
                      ) : null}
                    </Space>
                  </List.Item>
                )}
              />
            ) : (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={favoriteView ? '当前筛选下暂无收藏公告' : '当前筛选下暂无公告'} />
            )}

            <Divider orientation="left">项目时间线</Divider>
            {selectedTender.events.length ? (
              <Timeline
                items={selectedTender.events.map((event) => {
                  const eventLink = resolveNoticeLink({
                    ...selectedTender,
                    source_url: event.source_url,
                    title: event.event_title,
                  });
                  return {
                    children: (
                      <Space direction="vertical" size={2}>
                        <Tooltip title={eventLink.tooltip}>
                          <a href={eventLink.url} target="_blank" rel="noreferrer">
                            {event.event_title}
                          </a>
                        </Tooltip>
                        <Typography.Text type="secondary">
                          {event.event_type}
                          {event.event_time ? ` · ${dayjs(event.event_time).format('YYYY-MM-DD HH:mm')}` : ''}
                        </Typography.Text>
                      </Space>
                    ),
                  };
                })}
              />
            ) : (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={favoriteView ? '当前筛选下暂无收藏公告' : '当前筛选下暂无公告'} />
            )}
          </Space>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} />
        )}
      </Drawer>
    </Space>
  );
}

