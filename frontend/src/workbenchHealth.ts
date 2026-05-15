import type { DashboardSummary, Job, TenderSource } from './types';

const degradedJobStatuses = new Set<Job['status']>(['failed', 'partial_failed']);
const degradedAuthStatuses = new Set<TenderSource['auth_status']>(['expired', 'revoked', 'failed']);

export function isSourceAbnormal(source: TenderSource) {
  return (
    source.status !== 'active' ||
    source.failure_count >= 3 ||
    source.last_run_status === 'failed' ||
    source.last_run_status === 'partial_failed' ||
    degradedAuthStatuses.has(source.auth_status)
  );
}

export function sourceNeedsAuthorization(source: TenderSource) {
  const authManaged = source.auth_required || source.access_mode === 'authorized_account';
  return authManaged && source.auth_status !== 'authorized' && source.auth_status !== 'not_required';
}

export function isJobDegraded(job?: Job) {
  if (!job) return false;
  return degradedJobStatuses.has(job.status) || getJobFailureCount(job) > 0;
}

export function getJobFailureCount(job: Job) {
  const result = job.result;
  if (!result || typeof result !== 'object') {
    return 0;
  }

  const failed = getNumericRecordValue(result, 'failed');
  if (failed > 0) {
    return failed;
  }

  const items = (result as { items?: unknown }).items;
  if (Array.isArray(items)) {
    return items.filter((item) => Boolean((item as { error?: unknown }).error)).length;
  }

  return 0;
}

export function pendingWorkbenchDataCount(summary: Pick<
  DashboardSummary,
  'pending_source_url_reviews' | 'pending_data_quality_reviews' | 'failed_wechat_links' | 'failed_attachments'
>) {
  return (
    summary.pending_source_url_reviews +
    summary.pending_data_quality_reviews +
    summary.failed_wechat_links +
    summary.failed_attachments
  );
}

export function operationalRiskCount(summary: Pick<DashboardSummary, 'abnormal_sources' | 'degraded_jobs'>, jobs: Job[]) {
  const degradedVisibleJobs = jobs.filter(isJobDegraded).length;
  return Math.max(summary.abnormal_sources, summary.degraded_jobs, degradedVisibleJobs);
}

function getNumericRecordValue(record: object, key: string) {
  const value = (record as Record<string, unknown>)[key];
  return typeof value === 'number' && Number.isFinite(value) ? value : 0;
}
