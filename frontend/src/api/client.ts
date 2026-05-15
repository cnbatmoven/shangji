import type {
  CollectorRunResponse,
  DataQualityReview,
  DataQualityReviewList,
  DataQualityReviewResolveRequest,
  DataQualityReviewRunRequest,
  DataQualityReviewRunResponse,
  DashboardSummary,
  DiscoveredSourceCandidate,
  DiscoveredSourceCandidateList,
  DefaultScheduleResponse,
  Job,
  JobCreate,
  JobList,
  Opportunity,
  OpportunityDiscoverResponse,
  OpportunityNotificationSettings,
  OpportunityNotifyResponse,
  OpportunityPage,
  OpportunityQuery,
  OpportunityReminderRunResponse,
  OpportunityUpdate,
  Page,
  RendererHealth,
  ScheduledTask,
  ScheduledTaskCreate,
  ScheduledTaskList,
  ScheduledTaskRunLogList,
  ScheduledTaskUpdate,
  ScheduleSummary,
  SchedulerWorkerStatus,
  SourceAuthorization,
  SourceAuthorizationCompleteRequest,
  SourceAuthorizationRevokeRequest,
  SourceAuthorizationStartRequest,
  SourceRunLog,
  SourceUrlReview,
  SourceUrlReviewCandidateRunRequest,
  SourceUrlReviewCandidateRunResponse,
  SourceUrlReviewList,
  SourceUrlReviewResolveRequest,
  SourceUrlReviewRunRequest,
  SourceUrlReviewRunResponse,
  Subscription,
  Tender,
  TenderArchive,
  TenderArchivePage,
  TenderArchiveQuery,
  TenderDetail,
  TenderQuery,
  TenderSearchPage,
  TenderSource,
  WechatMpConfig,
  WechatMpConfigRead,
  WechatMpArticleLinkList,
  WechatMpOriginalNoticeAcceptRequest,
  WechatMpPublicImportRequest,
  WechatMpPublicImportResponse,
  WechatMpPublicSourceCreate,
  WechatMpPublicSourceRead,
  WechatMpPublicSourceSyncRequest,
  WechatMpValidationResponse,
  WechatMpSyncResponse,
} from '../types';
import { getApiBaseUrl, getInternalApiToken } from '../runtimeConfig';

const API_BASE_URL = getApiBaseUrl();

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...authHeaders(),
      ...(init?.headers || {}),
    },
  });

  if (!response.ok) {
    const message = formatErrorMessage(await response.text());
    throw new Error(message || `Request failed: ${response.status}`);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}

function authHeaders(): Record<string, string> {
  const token = getInternalApiToken().trim();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function formatErrorMessage(body: string): string {
  if (!body) {
    return '';
  }
  try {
    const parsed = JSON.parse(body) as { detail?: unknown; message?: unknown };
    const detail = parsed.detail ?? parsed.message;
    if (typeof detail === 'string') {
      return detail;
    }
    if (Array.isArray(detail)) {
      return detail
        .map((item) => {
          if (typeof item === 'string') {
            return item;
          }
          if (item && typeof item === 'object' && 'msg' in item) {
            return String((item as { msg: unknown }).msg);
          }
          return JSON.stringify(item);
        })
        .filter(Boolean)
        .join('; ');
    }
  } catch {
    return body;
  }
  return body;
}

function toQuery(params: object) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      query.set(key, String(value));
    }
  });
  const value = query.toString();
  return value ? `?${value}` : '';
}

export function listTenders(params: TenderQuery): Promise<TenderSearchPage> {
  return request<TenderSearchPage>(`/api/v1/search/tenders${toQuery(params)}`);
}

export function listArchivedTenders(params: TenderArchiveQuery): Promise<TenderArchivePage> {
  return request<TenderArchivePage>(`/api/v1/archives/tenders${toQuery(params)}`);
}

export function getArchivedTender(id: string): Promise<TenderArchive> {
  return request<TenderArchive>(`/api/v1/archives/tenders/${id}`);
}

export function getTender(id: string): Promise<TenderDetail> {
  return request<TenderDetail>(`/api/v1/tenders/${id}`);
}

export function favoriteTender(id: string): Promise<Tender> {
  return request<Tender>(`/api/v1/tenders/${id}/favorite`, {
    method: 'POST',
  });
}

export function unfavoriteTender(id: string): Promise<Tender> {
  return request<Tender>(`/api/v1/tenders/${id}/favorite`, {
    method: 'DELETE',
  });
}

export function listSources(): Promise<TenderSource[]> {
  return request<TenderSource[]>('/api/v1/sources');
}

export function listSourceLogs(sourceId: string, limit = 30): Promise<SourceRunLog[]> {
  return request<SourceRunLog[]>(`/api/v1/sources/${sourceId}/logs?limit=${limit}`);
}

export function runSourceNow(sourceId: string, limit = 20, pages = 1): Promise<CollectorRunResponse> {
  return request<CollectorRunResponse>(`/api/v1/sources/${sourceId}/run?limit=${limit}&pages=${pages}`, {
    method: 'POST',
  });
}

export function getSourceAuthorization(sourceId: string): Promise<SourceAuthorization> {
  return request<SourceAuthorization>(`/api/v1/sources/${sourceId}/authorization`);
}

export function startSourceAuthorization(
  sourceId: string,
  payload: SourceAuthorizationStartRequest = {},
): Promise<SourceAuthorization> {
  return request<SourceAuthorization>(`/api/v1/sources/${sourceId}/authorization/start`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function completeSourceAuthorization(
  sourceId: string,
  payload: SourceAuthorizationCompleteRequest = {},
): Promise<SourceAuthorization> {
  return request<SourceAuthorization>(`/api/v1/sources/${sourceId}/authorization/complete`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function revokeSourceAuthorization(
  sourceId: string,
  payload: SourceAuthorizationRevokeRequest = {},
): Promise<SourceAuthorization> {
  return request<SourceAuthorization>(`/api/v1/sources/${sourceId}/authorization/revoke`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function createSource(payload: Partial<TenderSource>): Promise<TenderSource> {
  return request<TenderSource>('/api/v1/sources', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateSource(id: string, payload: Partial<TenderSource>): Promise<TenderSource> {
  return request<TenderSource>(`/api/v1/sources/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function listSubscriptions(): Promise<Subscription[]> {
  return request<Subscription[]>('/api/v1/subscriptions');
}

export function createSubscription(payload: Partial<Subscription>): Promise<Subscription> {
  return request<Subscription>('/api/v1/subscriptions', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateSubscription(id: string, payload: Partial<Subscription>): Promise<Subscription> {
  return request<Subscription>(`/api/v1/subscriptions/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function deleteSubscription(id: string): Promise<void> {
  return request<void>(`/api/v1/subscriptions/${id}`, {
    method: 'DELETE',
  });
}

export function listSubscriptionMatches(id: string, page = 1, pageSize = 20): Promise<Page<Tender>> {
  return request<Page<Tender>>(`/api/v1/subscriptions/${id}/matches?page=${page}&page_size=${pageSize}`);
}

export function getDashboardSummary(): Promise<DashboardSummary> {
  return request<DashboardSummary>('/api/v1/dashboard/summary');
}

export function getRendererHealth(): Promise<RendererHealth> {
  return request<RendererHealth>('/api/v1/health/renderer');
}

export function listOpportunities(params: OpportunityQuery = {}): Promise<OpportunityPage> {
  return request<OpportunityPage>(`/api/v1/opportunities${toQuery(params)}`);
}

export function getOpportunity(id: string): Promise<Opportunity> {
  return request<Opportunity>(`/api/v1/opportunities/${id}`);
}

export function createOpportunityFromTender(
  tenderId: string,
  payload: Partial<Opportunity> = {},
): Promise<Opportunity> {
  return request<Opportunity>(`/api/v1/opportunities/from-tender/${tenderId}`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateOpportunity(id: string, payload: OpportunityUpdate): Promise<Opportunity> {
  return request<Opportunity>(`/api/v1/opportunities/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function addOpportunityFollowUp(
  id: string,
  payload: { action_type?: string; content: string; created_by?: string },
): Promise<Opportunity['follow_ups'][number]> {
  return request<Opportunity['follow_ups'][number]>(`/api/v1/opportunities/${id}/follow-ups`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function discoverOpportunities(payload: {
  scope?: string;
  owner_user?: string;
  owner_department?: string;
  limit?: number;
} = {}): Promise<OpportunityDiscoverResponse> {
  return request<OpportunityDiscoverResponse>('/api/v1/opportunities/discover', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function notifyOpportunity(
  id: string,
  payload: {
    channels?: Array<'email' | 'wecom' | 'feishu'>;
    recipients?: Record<string, unknown>;
    subject?: string;
    message?: string;
    mark_reminder_sent?: boolean;
  } = {},
): Promise<OpportunityNotifyResponse> {
  return request<OpportunityNotifyResponse>(`/api/v1/opportunities/${id}/notify`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function runOpportunityDeadlineReminders(limit = 50): Promise<OpportunityReminderRunResponse> {
  return request<OpportunityReminderRunResponse>(`/api/v1/opportunities/deadline-reminders/run?limit=${limit}`, {
    method: 'POST',
  });
}

export function getOpportunityNotificationSettings(): Promise<OpportunityNotificationSettings> {
  return request<OpportunityNotificationSettings>('/api/v1/opportunities/notification-settings');
}

export function runPublicCollector(limit = 20, pages = 1): Promise<CollectorRunResponse> {
  return request<CollectorRunResponse>('/api/v1/collectors/run', {
    method: 'POST',
    body: JSON.stringify({ source: 'public', limit, pages }),
  });
}

export function runCommercialVisibleCollector(limit = 20, pages = 1): Promise<CollectorRunResponse> {
  return request<CollectorRunResponse>('/api/v1/collectors/run', {
    method: 'POST',
    body: JSON.stringify({ source: 'commercial_visible', limit, pages }),
  });
}

export function createJob(payload: JobCreate): Promise<Job> {
  return request<Job>('/api/v1/jobs', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function getJob(id: string): Promise<Job> {
  return request<Job>(`/api/v1/jobs/${id}`);
}

export function listJobs(limit = 30): Promise<JobList> {
  return request<JobList>(`/api/v1/jobs?limit=${limit}`);
}

export function retryJob(id: string): Promise<Job> {
  return request<Job>(`/api/v1/jobs/${id}/retry`, {
    method: 'POST',
  });
}

export function createAttachmentArchiveJob(limit = 20): Promise<Job> {
  return createJob({ kind: 'attachment_archive', limit, pages: 1 });
}

export function createRetentionArchiveJob(limit = 100): Promise<Job> {
  return createJob({ kind: 'retention_archive', limit, pages: 1 });
}

export function listSourceUrlReviews(params: {
  status?: string;
  review_status?: string;
  page?: number;
  page_size?: number;
  limit?: number;
} = {}): Promise<SourceUrlReviewList> {
  return request<SourceUrlReviewList>(`/api/v1/maintenance/source-url-reviews${toQuery(params)}`);
}

export function runSourceUrlReviews(payload: SourceUrlReviewRunRequest): Promise<SourceUrlReviewRunResponse> {
  return request<SourceUrlReviewRunResponse>('/api/v1/maintenance/source-url-reviews/run', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function discoverSourceUrlReviewCandidates(
  payload: SourceUrlReviewCandidateRunRequest,
): Promise<SourceUrlReviewCandidateRunResponse> {
  return request<SourceUrlReviewCandidateRunResponse>('/api/v1/maintenance/source-url-reviews/discover-candidates', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function discoverOneSourceUrlReviewCandidate(id: string): Promise<SourceUrlReview> {
  return request<SourceUrlReview>(`/api/v1/maintenance/source-url-reviews/${id}/discover-candidates`, {
    method: 'POST',
  });
}

export function recheckSourceUrlReview(id: string, renderJs = true): Promise<SourceUrlReview> {
  return request<SourceUrlReview>(`/api/v1/maintenance/source-url-reviews/${id}/recheck?render_js=${renderJs}`, {
    method: 'POST',
  });
}

export function resolveSourceUrlReview(id: string, payload: SourceUrlReviewResolveRequest): Promise<SourceUrlReview> {
  return request<SourceUrlReview>(`/api/v1/maintenance/source-url-reviews/${id}/resolve`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function listDataQualityReviews(params: {
  status?: string;
  review_status?: string;
  limit?: number;
} = {}): Promise<DataQualityReviewList> {
  return request<DataQualityReviewList>(`/api/v1/maintenance/data-quality-reviews${toQuery(params)}`);
}

export function runDataQualityReviews(payload: DataQualityReviewRunRequest): Promise<DataQualityReviewRunResponse> {
  return request<DataQualityReviewRunResponse>('/api/v1/maintenance/data-quality-reviews/run', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function recheckDataQualityReview(id: string): Promise<DataQualityReview> {
  return request<DataQualityReview>(`/api/v1/maintenance/data-quality-reviews/${id}/recheck`, {
    method: 'POST',
  });
}

export function resolveDataQualityReview(
  id: string,
  payload: DataQualityReviewResolveRequest,
): Promise<DataQualityReview> {
  return request<DataQualityReview>(`/api/v1/maintenance/data-quality-reviews/${id}/resolve`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function listSchedules(): Promise<ScheduledTaskList> {
  return request<ScheduledTaskList>('/api/v1/schedules');
}

export function createSchedule(payload: ScheduledTaskCreate): Promise<ScheduledTask> {
  return request<ScheduledTask>('/api/v1/schedules', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function createDefaultSchedules(): Promise<DefaultScheduleResponse> {
  return request<DefaultScheduleResponse>('/api/v1/schedules/defaults', {
    method: 'POST',
  });
}

export function updateSchedule(id: string, payload: ScheduledTaskUpdate): Promise<ScheduledTask> {
  return request<ScheduledTask>(`/api/v1/schedules/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function deleteSchedule(id: string): Promise<void> {
  return request<void>(`/api/v1/schedules/${id}`, {
    method: 'DELETE',
  });
}

export function runScheduleNow(id: string): Promise<Job> {
  return request<Job>(`/api/v1/schedules/${id}/run-now`, {
    method: 'POST',
  });
}

export function listScheduleLogs(id: string, limit = 50): Promise<ScheduledTaskRunLogList> {
  return request<ScheduledTaskRunLogList>(`/api/v1/schedules/${id}/logs?limit=${limit}`);
}

export function getSchedulerWorkerStatus(): Promise<SchedulerWorkerStatus> {
  return request<SchedulerWorkerStatus>('/api/v1/schedules/worker-status');
}

export function getScheduleSummary(): Promise<ScheduleSummary> {
  return request<ScheduleSummary>('/api/v1/schedules/summary');
}

export function runSchedulerTick(): Promise<{ created_jobs: Job[]; retried_jobs: Job[]; refreshed: number }> {
  return request<{ created_jobs: Job[]; retried_jobs: Job[]; refreshed: number }>('/api/v1/schedules/tick', {
    method: 'POST',
  });
}

export function getWechatMpConfig(): Promise<WechatMpConfigRead> {
  return request<WechatMpConfigRead>('/api/v1/wechat-mp/config');
}

export function saveWechatMpConfig(payload: WechatMpConfig): Promise<WechatMpConfigRead> {
  return request<WechatMpConfigRead>('/api/v1/wechat-mp/config', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function runWechatMpSync(): Promise<WechatMpSyncResponse> {
  return request<WechatMpSyncResponse>('/api/v1/wechat-mp/sync', {
    method: 'POST',
  });
}

export function validateWechatMpConfig(): Promise<WechatMpValidationResponse> {
  return request<WechatMpValidationResponse>('/api/v1/wechat-mp/validate');
}

export async function uploadWechatMpCsv(file: File): Promise<{ path: string }> {
  const formData = new FormData();
  formData.append('file', file);
  const response = await fetch(`${API_BASE_URL}/api/v1/wechat-mp/upload-csv`, {
    method: 'POST',
    headers: authHeaders(),
    body: formData,
  });
  if (!response.ok) {
    const message = formatErrorMessage(await response.text());
    throw new Error(message || `Request failed: ${response.status}`);
  }
  return response.json() as Promise<{ path: string }>;
}

export function importWechatMpPublicLinks(payload: WechatMpPublicImportRequest): Promise<WechatMpPublicImportResponse> {
  return request<WechatMpPublicImportResponse>('/api/v1/wechat-mp/import-public-links', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function createWechatMpPublicSource(payload: WechatMpPublicSourceCreate): Promise<WechatMpPublicSourceRead> {
  return request<WechatMpPublicSourceRead>('/api/v1/wechat-mp/public-sources', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function syncWechatMpPublicSource(
  sourceId: string,
  payload: WechatMpPublicSourceSyncRequest = {},
): Promise<WechatMpPublicImportResponse> {
  return request<WechatMpPublicImportResponse>(`/api/v1/wechat-mp/public-sources/${sourceId}/sync`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function listWechatMpPublicLinks(params: {
  source_id?: string;
  status?: string;
  page?: number;
  page_size?: number;
  limit?: number;
} = {}): Promise<WechatMpArticleLinkList> {
  return request<WechatMpArticleLinkList>(`/api/v1/wechat-mp/public-links${toQuery(params)}`);
}

export function retryWechatMpPublicLink(linkId: string): Promise<WechatMpPublicImportResponse> {
  return request<WechatMpPublicImportResponse>(`/api/v1/wechat-mp/public-links/${linkId}/retry`, {
    method: 'POST',
  });
}

export function acceptWechatMpOriginalNoticeCandidate(
  linkId: string,
  candidateId: string,
  payload: WechatMpOriginalNoticeAcceptRequest = {},
): Promise<WechatMpPublicImportResponse> {
  return request<WechatMpPublicImportResponse>(
    `/api/v1/wechat-mp/public-links/${linkId}/original-candidates/${candidateId}/accept`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  );
}

export function listWechatMpDiscoveredSources(params: {
  status?: string;
  page?: number;
  page_size?: number;
  limit?: number;
} = {}): Promise<DiscoveredSourceCandidateList> {
  return request<DiscoveredSourceCandidateList>(`/api/v1/wechat-mp/discovered-sources${toQuery(params)}`);
}

export function connectWechatMpDiscoveredSource(candidateId: string): Promise<DiscoveredSourceCandidate> {
  return request<DiscoveredSourceCandidate>(`/api/v1/wechat-mp/discovered-sources/${candidateId}/connect`, {
    method: 'POST',
  });
}

export function ignoreWechatMpDiscoveredSource(candidateId: string): Promise<DiscoveredSourceCandidate> {
  return request<DiscoveredSourceCandidate>(`/api/v1/wechat-mp/discovered-sources/${candidateId}/ignore`, {
    method: 'POST',
  });
}
