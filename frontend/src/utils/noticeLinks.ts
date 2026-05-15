import type { Tender } from '../types';

export interface NoticeLinkTarget {
  source_url?: string;
  title?: string;
  source_name?: string;
  industry_tags?: string[];
}

export interface NoticeLinkResolution {
  url: string;
  label: string;
  tooltip: string;
  fallback: boolean;
  directUrl?: string;
}

function parseHttpUrl(value?: string) {
  const raw = value?.trim();
  if (!raw) {
    return null;
  }
  try {
    const url = new URL(raw);
    return url.protocol === 'http:' || url.protocol === 'https:' ? url : null;
  } catch {
    return null;
  }
}

function compactText(value?: string) {
  return (value || '').replace(/\s+/g, ' ').trim();
}

function buildSearchUrl(target: NoticeLinkTarget, host?: string) {
  const title = compactText(target.title);
  const source = compactText(target.source_name);
  const platformHint = host?.includes('ygp.gdzwfw.gov.cn')
    ? '广东公共资源交易平台 广东政府采购智慧云平台'
    : source || host || '招标公告';
  const query = compactText([title, platformHint, '原公告'].filter(Boolean).join(' '));
  return `https://www.baidu.com/s?wd=${encodeURIComponent(query || '招标公告 原公告')}`;
}

function isKnownBrokenNoticeUrl(url: URL, target: NoticeLinkTarget) {
  const host = url.hostname.toLowerCase();
  const raw = url.toString().toLowerCase();
  const tags = target.industry_tags?.join(' ') || '';

  if (raw.includes('undefined') || raw.includes('null') || raw.includes('tipspage')) {
    return true;
  }

  if (host.includes('ygp.gdzwfw.gov.cn')) {
    const hash = url.hash.toLowerCase();
    const isOldPortalDetail =
      hash.includes('/jygg/v') && (hash.includes('noticeid=') || url.searchParams.has('noticeId'));
    const isGovernmentProcurement = `${target.source_name || ''} ${tags}`.includes('政府采购');
    return isOldPortalDetail || isGovernmentProcurement;
  }

  return false;
}

export function resolveNoticeLink(target: NoticeLinkTarget | Tender): NoticeLinkResolution {
  const parsed = parseHttpUrl(target.source_url);
  if (!parsed) {
    return {
      url: buildSearchUrl(target),
      label: '来源检索',
      tooltip: '原链接缺失或格式异常，已改为按项目标题检索来源页面',
      fallback: true,
    };
  }

  if (isKnownBrokenNoticeUrl(parsed, target)) {
    return {
      url: buildSearchUrl(target, parsed.hostname),
      label: '来源检索',
      tooltip: '该来源的直达详情页不稳定，已改为按标题检索原公告',
      fallback: true,
      directUrl: target.source_url,
    };
  }

  return {
    url: parsed.toString(),
    label: '原始公告',
    tooltip: '打开原始公告',
    fallback: false,
    directUrl: parsed.toString(),
  };
}
