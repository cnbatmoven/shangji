import { getJob } from '../api/client';
import { buildWechatBookmarklet } from '../runtimeConfig';
import type {
  DiscoveredSourceCandidate,
  Job,
  WechatMpAccount,
  WechatMpOriginalNoticeCandidate,
  WechatMpPublicImportItem,
  WechatMpSyncMode,
} from '../types';

export const defaultAccount = (index: number): WechatMpAccount => ({
  name: `微信公众号 ${index}`,
  wechat_id: '',
  base_url: 'https://mp.weixin.qq.com/',
  region: '全国',
  industry: '招投标',
  owner: '数据运营',
  auth_basis: '公众号运营方授权/内部订阅授权',
  compliance_status: 'confirmed',
  priority: 3,
  crawl_interval_minutes: 1440,
  notes: '',
  sync_mode: 'article_csv',
  app_id_env: `WECHAT_MP_${index}_APP_ID`,
  app_secret_env: `WECHAT_MP_${index}_APP_SECRET`,
  article_csv: `data/wechat-mp/account-${index}.csv`,
  tender_csv: '',
  fetch_article_html: true,
  limit: 20,
  since_days: 2,
});

export const syncModeOptions: Array<{ value: WechatMpSyncMode; label: string }> = [
  { value: 'wechat_freepublish_api', label: '授权 API' },
  { value: 'article_csv', label: '文章链接清单' },
  { value: 'tender_csv', label: '标准标讯 CSV' },
];

export const bookmarkletHref = buildWechatBookmarklet();

const delay = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms));

export function extractLinks(value: string): string[] {
  const matches = value.match(/https?:\/\/[^\s，,；;]+/g) || [];
  return Array.from(new Set(matches.map((item) => item.trim()).filter(Boolean)));
}

export function isCandidateSyncReady(record: DiscoveredSourceCandidate) {
  return record.evidence?.sync_ready === true;
}

export function candidateEvidenceString(record: DiscoveredSourceCandidate, key: string) {
  const value = record.evidence?.[key];
  return typeof value === 'string' && value.trim() ? value : undefined;
}

export function candidateLookupUrl(record: DiscoveredSourceCandidate) {
  const evidenceUrl = candidateEvidenceString(record, 'source_lookup_url');
  if (evidenceUrl) {
    return evidenceUrl;
  }
  const query = [
    record.sample_project_number,
    record.sample_title,
    record.sample_buyer_name,
    record.source_name,
    record.domain,
    '招标 公告 来源',
  ]
    .filter(Boolean)
    .join(' ');
  return `https://www.baidu.com/s?wd=${encodeURIComponent(query)}`;
}

export function preferredOriginalNoticeUrl(record: Pick<WechatMpPublicImportItem, 'original_notice_url' | 'original_links'>) {
  return record.original_notice_url || record.original_links?.[0] || '';
}

export function candidateEvidenceText(candidate: WechatMpOriginalNoticeCandidate, key: string) {
  const value = candidate.evidence?.[key];
  return typeof value === 'string' && value.trim() ? value : undefined;
}

export async function waitForJob(job: Job): Promise<Job> {
  let current = job;
  for (let index = 0; index < 120; index += 1) {
    if (['success', 'partial_failed', 'failed'].includes(current.status)) {
      return current;
    }
    await delay(1500);
    current = await getJob(job.id);
  }
  throw new Error('同步任务仍在运行，请稍后刷新查看结果');
}

export function syncModeLabel(value?: string) {
  if (value === 'wechat_freepublish_api') {
    return '授权 API';
  }
  if (value === 'tender_csv') {
    return '标讯 CSV';
  }
  return '文章清单';
}

export function sourceTypeLabel(value?: string) {
  const mapping: Record<string, string> = {
    brand_sourcing: '品牌寻源',
    enterprise_sourcing: '企业采购',
    public_procurement: '政府采购',
    public_resource_exchange: '公共资源',
    public_tender_service: '招标服务',
    website: '公开网站',
  };
  return mapping[value || ''] || value || '-';
}
