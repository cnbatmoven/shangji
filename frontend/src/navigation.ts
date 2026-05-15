import type { OpportunityQuery, TenderQuery } from './types';

export type AppViewKey =
  | 'workbench'
  | 'tenders'
  | 'tender-raw'
  | 'opportunities'
  | 'favorites'
  | 'archives'
  | 'sources'
  | 'source-reviews'
  | 'wechat-mp'
  | 'jobs'
  | 'schedules'
  | 'subscriptions'
  | 'dashboard';

export type SourceFilter = 'active' | 'auth-required' | 'abnormal';

export type NavigationOptions = {
  tenderPreset?: 'today';
  tenderQuery?: Partial<TenderQuery>;
  tenderId?: string;
  opportunityQuery?: Partial<OpportunityQuery>;
  opportunityId?: string;
  sourceFilter?: SourceFilter;
  sourceId?: string;
};

export const appViewKeys: AppViewKey[] = [
  'workbench',
  'tenders',
  'tender-raw',
  'opportunities',
  'favorites',
  'archives',
  'sources',
  'source-reviews',
  'wechat-mp',
  'jobs',
  'schedules',
  'subscriptions',
  'dashboard',
];

export function readNavigationFromSearch(search: string): { key: AppViewKey; options: NavigationOptions } {
  const params = new URLSearchParams(search);
  const view = params.get('view') || 'workbench';
  const key = isViewKey(view) ? view : 'workbench';
  const preset = params.get('preset');
  const options: NavigationOptions = {};
  if (isTenderLikeView(key) && preset === 'today') {
    options.tenderPreset = 'today';
  }
  if (isTenderLikeView(key)) {
    const tenderQuery = readTenderQuery(params);
    if (Object.keys(tenderQuery).length) {
      options.tenderQuery = tenderQuery;
    }
    const tenderId = params.get('tender_id');
    if (tenderId) {
      options.tenderId = tenderId;
    }
  }
  if (key === 'opportunities') {
    const opportunityQuery = readOpportunityQuery(params);
    if (Object.keys(opportunityQuery).length) {
      options.opportunityQuery = opportunityQuery;
    }
    const opportunityId = params.get('opportunity_id');
    if (opportunityId) {
      options.opportunityId = opportunityId;
    }
  }
  if (key === 'sources') {
    const sourceFilter = params.get('source_filter');
    if (isSourceFilter(sourceFilter)) {
      options.sourceFilter = sourceFilter;
    }
    const sourceId = params.get('source_id');
    if (sourceId) {
      options.sourceId = sourceId;
    }
  }
  return {
    key,
    options,
  };
}

export function buildNavigationUrl(pathname: string, key: AppViewKey, options: NavigationOptions = {}) {
  const params = new URLSearchParams();
  params.set('view', key);
  if (isTenderLikeView(key) && options.tenderPreset) {
    params.set('preset', options.tenderPreset);
  }
  if (isTenderLikeView(key)) {
    writeQuery(params, options.tenderQuery, tenderQueryKeys);
    if (options.tenderId) {
      params.set('tender_id', options.tenderId);
    }
  }
  if (key === 'opportunities') {
    writeQuery(params, options.opportunityQuery, opportunityQueryKeys);
    if (options.opportunityId) {
      params.set('opportunity_id', options.opportunityId);
    }
  }
  if (key === 'sources') {
    if (options.sourceFilter) {
      params.set('source_filter', options.sourceFilter);
    }
    if (options.sourceId) {
      params.set('source_id', options.sourceId);
    }
  }
  return `${pathname}?${params.toString()}`;
}

export function isViewKey(value: string): value is AppViewKey {
  return appViewKeys.includes(value as AppViewKey);
}

const tenderQueryKeys: Array<keyof TenderQuery> = [
  'q',
  'region_name',
  'announcement_type',
  'source_type',
  'brand',
  'category',
  'created_from',
  'created_to',
  'scope',
  'favorite_only',
];

const opportunityQueryKeys: Array<keyof OpportunityQuery> = [
  'q',
  'status',
  'owner_department',
  'owner_user',
  'favorite_only',
  'include_ignored',
  'reminder_due',
];

function readTenderQuery(params: URLSearchParams): Partial<TenderQuery> {
  const query: Partial<TenderQuery> = {};
  readString(params, query, tenderQueryKeys);
  readBoolean(params, query, ['favorite_only']);
  return query;
}

function readOpportunityQuery(params: URLSearchParams): Partial<OpportunityQuery> {
  const query: Partial<OpportunityQuery> = {};
  readString(params, query, opportunityQueryKeys);
  readBoolean(params, query, ['favorite_only', 'include_ignored', 'reminder_due']);
  return query;
}

function readString<T extends object>(params: URLSearchParams, target: T, keys: Array<keyof T>) {
  keys.forEach((key) => {
    const raw = params.get(String(key));
    if (raw) {
      target[key] = raw as T[keyof T];
    }
  });
}

function readBoolean<T extends object>(params: URLSearchParams, target: T, keys: Array<keyof T>) {
  keys.forEach((key) => {
    const raw = params.get(String(key));
    if (raw === 'true' || raw === 'false') {
      target[key] = (raw === 'true') as T[keyof T];
    }
  });
}

function writeQuery<T extends object>(params: URLSearchParams, query: Partial<T> | undefined, keys: Array<keyof T>) {
  if (!query) {
    return;
  }
  keys.forEach((key) => {
    const value = query[key];
    if (value !== undefined && value !== null && value !== '') {
      params.set(String(key), String(value));
    }
  });
}

function isSourceFilter(value: string | null): value is SourceFilter {
  return value === 'active' || value === 'auth-required' || value === 'abnormal';
}

function isTenderLikeView(key: AppViewKey) {
  return key === 'tenders' || key === 'tender-raw' || key === 'favorites';
}
