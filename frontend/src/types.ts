export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface SearchBucket {
  key: string;
  count: number;
}

export interface TenderSearchPage extends Page<Tender> {
  aggregations?: Record<string, SearchBucket[]>;
}

export interface TenderArchive {
  id: string;
  original_tender_id: string;
  source_id: string;
  source_name: string;
  source_url: string;
  title: string;
  announcement_type: string;
  procurement_method?: string;
  buyer_name?: string;
  agency_name?: string;
  region_code?: string;
  region_name?: string;
  industry_tags: string[];
  keywords: string[];
  budget_amount?: string;
  currency: string;
  publish_time?: string;
  bid_deadline?: string;
  status: string;
  business_category?: string;
  category_confidence?: number;
  category_reason?: string;
  category_source?: string;
  category_model?: string;
  category_classified_at?: string;
  content_hash: string;
  project_key: string;
  text_excerpt?: string;
  payload: Record<string, unknown>;
  archive_tier: string;
  archive_reason: string;
  cold_storage_path?: string;
  archived_at: string;
}

export type TenderArchivePage = Page<TenderArchive>;

export interface Tender {
  id: string;
  is_favorite?: boolean;
  source_url_review_status?: SourceUrlReviewStatus | 'unreviewed';
  source_url_review_state?: SourceUrlReviewState;
  source_url_review_reason?: string;
  source_id: string;
  source_name: string;
  source_url: string;
  title: string;
  announcement_type: string;
  procurement_method?: string;
  buyer_name?: string;
  agency_name?: string;
  region_name?: string;
  industry_tags: string[];
  keywords: string[];
  budget_amount?: string;
  currency: string;
  publish_time?: string;
  bid_deadline?: string;
  status: string;
  business_category?: string;
  category_confidence?: number;
  category_reason?: string;
  category_source?: string;
  category_model?: string;
  category_classified_at?: string;
  raw_content?: string;
  normalized_text?: string;
  content_hash: string;
  project_key: string;
  created_at: string;
  updated_at: string;
  highlight?: Record<string, string[]>;
}

export interface TenderAttachment {
  id: string;
  tender_id: string;
  source_url: string;
  file_name?: string;
  file_type?: string;
  storage_path?: string;
  file_hash?: string;
  ocr_text?: string;
  status: string;
  error_message?: string;
  downloaded_at?: string;
  created_at: string;
}

export interface TenderEvent {
  id: string;
  tender_id: string;
  project_key: string;
  event_type: string;
  event_title: string;
  event_time?: string;
  source_url: string;
  content_hash: string;
  created_at: string;
}

export interface TenderDetail extends Tender {
  attachments: TenderAttachment[];
  events: TenderEvent[];
}

export interface TenderSource {
  id: string;
  name: string;
  source_type: string;
  access_mode: 'public_web' | 'email_subscription' | 'file_import' | 'authorized_account';
  access_config: Record<string, unknown>;
  base_url: string;
  region?: string;
  industry?: string;
  priority: number;
  status: string;
  auth_required: boolean;
  auth_status: 'not_required' | 'pending_login' | 'waiting_login' | 'authorized' | 'expired' | 'revoked' | 'failed';
  auth_last_verified_at?: string;
  auth_session_expires_at?: string;
  auth_basis?: string;
  owner?: string;
  compliance_status: string;
  crawl_interval_minutes: number;
  last_crawled_at?: string;
  last_seen_publish_time?: string;
  last_seen_source_url?: string;
  failure_count: number;
  last_run_status?: string;
  last_run_error?: string;
  last_run_at?: string;
  notes?: string;
  created_at: string;
  updated_at: string;
}

export interface SourceAuthorization {
  source_id: string;
  source_name: string;
  auth_required: boolean;
  auth_status: TenderSource['auth_status'];
  login_url?: string;
  verification_url?: string;
  authorized_by?: string;
  session_id?: string;
  hosted_browser_started: boolean;
  expires_at?: string;
  last_verified_at?: string;
  can_sync: boolean;
  message: string;
}

export interface SourceAuthorizationStartRequest {
  authorized_by?: string;
  verification_url?: string;
  notes?: string;
}

export interface SourceAuthorizationCompleteRequest {
  authorized_by?: string;
  verification_url?: string;
  session_payload?: Record<string, unknown>;
  expires_at?: string;
  expires_in_hours?: number;
  notes?: string;
}

export interface SourceAuthorizationRevokeRequest {
  revoked_by?: string;
  reason?: string;
}

export interface SourceRunLog {
  id: string;
  source_id: string;
  source_key: string;
  source_name: string;
  job_id?: string;
  status: string;
  fetched: number;
  ingested: number;
  updated: number;
  skipped: number;
  error_message?: string;
  created_at: string;
}

export type SourceUrlReviewStatus = 'valid' | 'needs_render' | 'needs_review' | 'invalid_source_url';
export type SourceUrlReviewState = 'pending' | 'resolved' | 'ignored';

export interface SourceUrlReview {
  id: string;
  tender_id: string;
  source_id: string;
  source_name: string;
  tender_title: string;
  source_url: string;
  final_url?: string;
  page_title?: string;
  status: SourceUrlReviewStatus;
  review_status: SourceUrlReviewState;
  reason?: string;
  evidence: Record<string, unknown>;
  candidates?: SourceUrlReviewCandidate[];
  checked_count: number;
  checked_at: string;
  resolved_by?: string;
  resolved_at?: string;
  resolution_note?: string;
  created_at: string;
  updated_at: string;
}

export interface SourceUrlReviewCandidate {
  url: string;
  final_url?: string;
  label?: string;
  score: number;
  validation_status: string;
  validation_error?: string;
  is_attachment: boolean;
  evidence: Record<string, unknown>;
}

export interface SourceUrlReviewList {
  items: SourceUrlReview[];
  total: number;
  page: number;
  page_size: number;
  summary: Record<string, number>;
}

export interface SourceUrlReviewRunRequest {
  limit: number;
  render_js: boolean;
  status?: SourceUrlReviewStatus;
  review_status?: SourceUrlReviewState;
}

export interface SourceUrlReviewCandidateRunRequest {
  limit: number;
  status?: SourceUrlReviewStatus;
  review_status?: SourceUrlReviewState;
}

export interface SourceUrlReviewRunResponse {
  scanned: number;
  valid: number;
  needs_render: number;
  needs_review: number;
  invalid_source_url: number;
  items: SourceUrlReview[];
}

export interface SourceUrlReviewCandidateRunResponse {
  scanned: number;
  with_candidates: number;
  no_candidates: number;
  items: SourceUrlReview[];
}

export interface SourceUrlReviewResolveRequest {
  review_status: SourceUrlReviewState;
  resolved_by?: string;
  note?: string;
  manual_source_url?: string;
  apply_final_url?: boolean;
}

export type DataQualityReviewStatus = 'valid' | 'needs_review';
export type DataQualityReviewState = 'pending' | 'resolved' | 'ignored';

export interface DataQualityIssue {
  type: string;
  field: string;
  message: string;
  severity: 'warning' | 'error';
  value?: unknown;
  suggestion?: unknown;
}

export interface DataQualityReview {
  id: string;
  tender_id: string;
  source_id: string;
  source_name: string;
  tender_title: string;
  status: DataQualityReviewStatus;
  review_status: DataQualityReviewState;
  issue_count: number;
  issues: DataQualityIssue[];
  evidence: Record<string, unknown>;
  checked_count: number;
  checked_at: string;
  resolved_by?: string;
  resolved_at?: string;
  resolution_note?: string;
  created_at: string;
  updated_at: string;
}

export interface DataQualityReviewList {
  items: DataQualityReview[];
  total: number;
  summary: Record<string, number>;
}

export interface DataQualityReviewRunRequest {
  limit: number;
}

export interface DataQualityReviewRunResponse {
  scanned: number;
  valid: number;
  needs_review: number;
  issues: number;
  items: DataQualityReview[];
}

export interface DataQualityReviewResolveRequest {
  review_status: DataQualityReviewState;
  resolved_by?: string;
  note?: string;
}

export interface Subscription {
  id: string;
  name: string;
  owner_department: string;
  owner_user?: string;
  match_mode: 'any' | 'all';
  keywords: string[];
  excluded_keywords: string[];
  regions: string[];
  source_types: string[];
  announcement_types: string[];
  min_budget_amount?: string | number;
  channels: string[];
  status: string;
  matched_count?: number;
  last_matched_at?: string;
  created_at: string;
  updated_at: string;
}

export interface DistributionItem {
  name: string;
  count: number;
}

export interface DashboardSummary {
  today_new_tenders: number;
  active_opportunities: number;
  source_online_rate: number;
  abnormal_sources: number;
  degraded_jobs: number;
  recent_job_total: number;
  recent_job_failed: number;
  recent_job_success_rate: number;
  pending_source_url_reviews: number;
  source_url_needs_render: number;
  pending_data_quality_reviews: number;
  failed_wechat_links: number;
  failed_attachments: number;
  total_tenders: number;
  total_sources: number;
  active_subscriptions: number;
  source_type_distribution: DistributionItem[];
  industry_distribution: DistributionItem[];
  region_distribution: DistributionItem[];
  recent_tenders: Tender[];
}

export interface RendererHealth {
  status: string;
  enabled: boolean;
  node_command?: string;
  node_found?: boolean;
  script_exists?: boolean;
  channel?: string;
  max_concurrency?: number;
  error?: string;
}

export type OpportunityStatus =
  | 'new'
  | 'followed'
  | 'evaluating'
  | 'preparing_bid'
  | 'abandoned'
  | 'won'
  | 'lost';

export interface OpportunityTender {
  id: string;
  source_id: string;
  source_name: string;
  source_url: string;
  title: string;
  announcement_type: string;
  procurement_method?: string;
  buyer_name?: string;
  agency_name?: string;
  region_name?: string;
  industry_tags: string[];
  keywords: string[];
  budget_amount?: string | number;
  currency: string;
  publish_time?: string;
  bid_deadline?: string;
  status: string;
  business_category?: string;
}

export interface OpportunityFollowUp {
  id: string;
  opportunity_id: string;
  action_type: string;
  content: string;
  status_from?: string;
  status_to?: string;
  created_by?: string;
  created_at: string;
}

export interface OpportunityNotificationLog {
  id: string;
  opportunity_id: string;
  channel: string;
  recipient?: string;
  status: string;
  subject?: string;
  message?: string;
  error_message?: string;
  sent_at?: string;
  created_at: string;
}

export interface Opportunity {
  id: string;
  tender_id: string;
  status: OpportunityStatus;
  owner_department?: string;
  owner_user: string;
  collaborators: string[];
  note?: string;
  abandon_reason?: string;
  is_favorite: boolean;
  is_ignored: boolean;
  suppress_reminder: boolean;
  reminder_at?: string;
  reminder_sent_at?: string;
  reminder_channels: Array<'email' | 'wecom'>;
  notification_recipients: Record<string, unknown>;
  created_by?: string;
  updated_by?: string;
  created_at: string;
  updated_at: string;
  tender?: OpportunityTender;
  follow_ups: OpportunityFollowUp[];
  notification_logs: OpportunityNotificationLog[];
}

export interface OpportunityPage extends Page<Opportunity> {}

export interface OpportunityQuery {
  q?: string;
  status?: OpportunityStatus;
  owner_department?: string;
  owner_user?: string;
  favorite_only?: boolean;
  include_ignored?: boolean;
  reminder_due?: boolean;
  page?: number;
  page_size?: number;
}

export type OpportunityUpdate = Partial<
  Pick<
    Opportunity,
    | 'status'
    | 'owner_department'
    | 'owner_user'
    | 'collaborators'
    | 'note'
    | 'abandon_reason'
    | 'is_favorite'
    | 'is_ignored'
    | 'suppress_reminder'
    | 'reminder_channels'
    | 'notification_recipients'
  >
> & {
  reminder_at?: string | null;
  updated_by?: string;
  follow_up?: string;
};

export interface OpportunityDiscoverResponse {
  created: number;
  skipped: number;
  items: Opportunity[];
}

export interface OpportunityNotifyResponse {
  items: OpportunityNotificationLog[];
}

export interface OpportunityReminderRunResponse {
  scanned: number;
  notified: number;
  logs: OpportunityNotificationLog[];
}

export interface OpportunityNotificationSettings {
  channels: Array<{
    channel: string;
    configured: boolean;
    enabled: boolean;
    detail: string;
  }>;
}

export interface CollectorRunItem {
  source: string;
  source_name: string;
  fetched: number;
  ingested: number;
  updated?: number;
  skipped?: number;
  skip_reasons?: Record<string, number>;
  error?: string;
}

export interface CollectorRunResponse {
  items: CollectorRunItem[];
  total_fetched: number;
  total_ingested: number;
  total_updated?: number;
  total_skipped?: number;
}

export type JobKind =
  | 'collector'
  | 'wechat_mp'
  | 'attachment_archive'
  | 'retention_archive'
  | 'opensearch_reindex'
  | 'opportunity_deadline_reminder'
  | 'source_url_review'
  | 'data_quality_review';
export type JobStatus = 'pending' | 'running' | 'success' | 'partial_failed' | 'failed';

export interface Job {
  id: string;
  kind: JobKind;
  status: JobStatus;
  source?: string;
  pages: number;
  limit: number;
  params: Record<string, unknown>;
  result?: CollectorRunResponse | WechatMpSyncResponse | Record<string, unknown>;
  error?: string;
  created_at: string;
  updated_at: string;
  started_at?: string;
  finished_at?: string;
}

export interface JobCreate {
  kind: JobKind;
  source?: string;
  pages?: number;
  limit?: number;
  params?: Record<string, unknown>;
}

export interface JobList {
  items: Job[];
}

export type ScheduleStatus = 'active' | 'paused';
export type ScheduleType = 'daily' | 'interval';

export interface ScheduledTask {
  id: string;
  name: string;
  kind: JobKind;
  source?: string;
  pages: number;
  limit: number;
  params: Record<string, unknown>;
  status: ScheduleStatus;
  schedule_type: ScheduleType;
  daily_time?: string;
  interval_minutes?: number;
  timezone: string;
  max_retries: number;
  retry_count: number;
  next_run_at?: string;
  last_run_at?: string;
  last_job_id?: string;
  last_status?: JobStatus;
  last_error?: string;
  created_at: string;
  updated_at: string;
}

export interface ScheduledTaskCreate {
  name: string;
  kind: JobKind;
  source?: string;
  pages?: number;
  limit?: number;
  params?: Record<string, unknown>;
  status?: ScheduleStatus;
  schedule_type?: ScheduleType;
  daily_time?: string;
  interval_minutes?: number;
  timezone?: string;
  max_retries?: number;
}

export type ScheduledTaskUpdate = Partial<ScheduledTaskCreate>;

export interface ScheduledTaskList {
  items: ScheduledTask[];
}

export interface ScheduledTaskRunLog {
  id: string;
  scheduled_task_id: string;
  task_name: string;
  kind: string;
  source?: string;
  trigger_reason: string;
  job_id: string;
  job_status: JobStatus;
  error_message?: string;
  job_started_at?: string;
  job_finished_at?: string;
  duration_seconds?: number;
  result_summary: Record<string, number>;
  created_at: string;
  updated_at: string;
}

export interface ScheduledTaskRunLogList {
  items: ScheduledTaskRunLog[];
}

export interface SchedulerWorkerStatus {
  status: 'ok' | 'failed' | 'stale' | 'unknown';
  is_stale: boolean;
  stale_after_seconds: number;
  worker_id?: string;
  last_heartbeat_at?: string;
  last_tick_created: number;
  last_tick_retried: number;
  last_tick_refreshed: number;
  error_message?: string;
  message: string;
}

export interface ScheduleSummary {
  total: number;
  active: number;
  paused: number;
  due_now: number;
  running: number;
  failed: number;
  recent_total: number;
  recent_success: number;
  recent_failed: number;
  recent_success_rate: number;
  next_run_at?: string;
}

export interface DefaultScheduleResponse {
  created: ScheduledTask[];
  skipped: ScheduledTask[];
}

export type WechatMpSyncMode = 'wechat_freepublish_api' | 'article_csv' | 'tender_csv';

export interface WechatMpAccount {
  name: string;
  wechat_id?: string;
  base_url: string;
  region: string;
  industry: string;
  owner: string;
  auth_basis: string;
  compliance_status: string;
  priority: number;
  crawl_interval_minutes: number;
  notes?: string;
  sync_mode: WechatMpSyncMode;
  app_id_env?: string;
  app_secret_env?: string;
  article_csv?: string;
  tender_csv?: string;
  fetch_article_html: boolean;
  limit: number;
  since_days: number;
}

export interface WechatMpConfig {
  api_base_url: string;
  default_since_days: number;
  accounts: WechatMpAccount[];
}

export interface WechatMpConfigRead extends WechatMpConfig {
  config_exists: boolean;
  config_path: string;
}

export interface WechatMpSyncItem {
  source_name: string;
  mode: string;
  fetched: number;
  ingested: number;
  skipped: number;
  errors: string[];
}

export interface WechatMpSyncResponse {
  accounts: number;
  total_fetched: number;
  total_ingested: number;
  items: WechatMpSyncItem[];
}

export interface WechatMpValidationItem {
  name: string;
  sync_mode: string;
  ok: boolean;
  errors: string[];
}

export interface WechatMpValidationResponse {
  valid: boolean;
  items: WechatMpValidationItem[];
}

export interface WechatMpPublicImportRequest {
  links: string[];
  source_id?: string;
  source_name: string;
  auto_detect_account: boolean;
  skip_existing: boolean;
  region: string;
  industry: string;
  owner: string;
  priority: number;
  fetch_timeout_seconds: number;
}

export type WechatMpOriginalNoticeValidationStatus = 'accepted' | 'rejected' | 'error' | 'unverified';
export type WechatMpLinkQualityStatus =
  | 'confirmed_original'
  | 'candidate_pending'
  | 'article_only'
  | 'failed'
  | 'needs_review';

export interface WechatMpOriginalNoticeCandidate {
  id?: string;
  article_link_id?: string;
  url: string;
  final_url?: string;
  label?: string;
  score: number;
  is_attachment: boolean;
  notice_detail_validated?: boolean | null;
  validation_status: WechatMpOriginalNoticeValidationStatus;
  validation_error?: string;
  evidence: Record<string, unknown>;
  candidate_order: number;
  created_at?: string;
  updated_at?: string;
}

export interface WechatMpOriginalNoticeAcceptRequest {
  selected_by?: string;
  reingest?: boolean;
  note?: string;
}

export interface WechatMpPublicImportItem {
  input_url: string;
  status: 'ingested' | 'duplicate' | 'failed';
  link_id?: string;
  account_name?: string;
  title?: string;
  tender_id?: string;
  source_url?: string;
  original_notice_url?: string;
  original_links: string[];
  candidates: WechatMpOriginalNoticeCandidate[];
  quality_status: WechatMpLinkQualityStatus;
  quality_reason: string;
  candidate_count: number;
  accepted_candidate_count: number;
  source_lookup_url?: string;
  attachment_count: number;
  project_number?: string;
  error?: string;
}

export interface WechatMpPublicImportResponse {
  total: number;
  ingested: number;
  duplicates: number;
  failed: number;
  items: WechatMpPublicImportItem[];
}

export interface WechatMpPublicSourceSyncRequest {
  statuses?: WechatMpArticleLinkStatus[];
  include_ingested?: boolean;
  limit?: number;
  fetch_timeout_seconds?: number;
}

export interface WechatMpPublicSourceCreate {
  name: string;
  region: string;
  industry: string;
  owner: string;
  priority: number;
  notes?: string;
}

export interface WechatMpPublicSourceRead {
  id: string;
  name: string;
  source_type: string;
  access_mode: string;
  base_url: string;
  region?: string;
  industry?: string;
  owner?: string;
  priority: number;
  status: string;
  created_at: string;
  updated_at: string;
}

export type WechatMpArticleLinkStatus = 'pending' | 'ingested' | 'failed';

export interface WechatMpArticleLink {
  id: string;
  source_id: string;
  tender_id?: string;
  article_url: string;
  account_name?: string;
  title?: string;
  status: WechatMpArticleLinkStatus;
  original_notice_url?: string;
  source_lookup_url?: string;
  candidates: WechatMpOriginalNoticeCandidate[];
  quality_status: WechatMpLinkQualityStatus;
  quality_reason: string;
  candidate_count: number;
  accepted_candidate_count: number;
  project_number?: string;
  attachment_count: number;
  retry_count: number;
  last_error?: string;
  fetched_at?: string;
  ingested_at?: string;
  created_at: string;
  updated_at: string;
}

export interface WechatMpArticleLinkList {
  items: WechatMpArticleLink[];
  total: number;
  page: number;
  page_size: number;
}

export type DiscoveredSourceStatus = 'pending_review' | 'connected' | 'ignored';

export interface DiscoveredSourceCandidate {
  id: string;
  source_key: string;
  source_name: string;
  source_type: string;
  access_mode: string;
  base_url: string;
  domain: string;
  status: DiscoveredSourceStatus;
  confidence: number;
  discovered_count: number;
  sample_title?: string;
  sample_project_number?: string;
  sample_buyer_name?: string;
  discovered_from_source_id?: string;
  discovered_from_link_id?: string;
  connected_source_id?: string;
  evidence: Record<string, unknown>;
  notes?: string;
  first_seen_at: string;
  last_seen_at: string;
  created_at: string;
  updated_at: string;
}

export interface DiscoveredSourceCandidateList {
  items: DiscoveredSourceCandidate[];
  total: number;
  page: number;
  page_size: number;
}

export interface TenderQuery {
  q?: string;
  region_name?: string;
  announcement_type?: string;
  source_type?: string;
  brand?: string;
  category?: string;
  created_from?: string;
  created_to?: string;
  scope?: 'useful' | 'all' | 'raw';
  favorite_only?: boolean;
  page?: number;
  page_size?: number;
}

export interface TenderArchiveQuery {
  q?: string;
  region_name?: string;
  announcement_type?: string;
  category?: string;
  page?: number;
  page_size?: number;
}
