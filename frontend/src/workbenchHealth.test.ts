import { describe, expect, it } from 'vitest';
import {
  getJobFailureCount,
  isJobDegraded,
  isSourceAbnormal,
  operationalRiskCount,
  pendingWorkbenchDataCount,
  sourceNeedsAuthorization,
} from './workbenchHealth';
import type { DashboardSummary, Job, TenderSource } from './types';

const source = (overrides: Partial<TenderSource>): TenderSource => ({
  id: 'source-1',
  name: 'source',
  source_type: 'public',
  access_mode: 'public_web',
  access_config: {},
  base_url: 'https://example.test',
  priority: 5,
  status: 'active',
  auth_required: false,
  auth_status: 'not_required',
  compliance_status: 'approved',
  crawl_interval_minutes: 240,
  failure_count: 0,
  created_at: '2026-05-13T00:00:00Z',
  updated_at: '2026-05-13T00:00:00Z',
  ...overrides,
});

const job = (overrides: Partial<Job>): Job => ({
  id: 'job-1',
  kind: 'collector',
  status: 'success',
  pages: 1,
  limit: 20,
  params: {},
  created_at: '2026-05-13T00:00:00Z',
  updated_at: '2026-05-13T00:00:00Z',
  ...overrides,
});

describe('workbench health helpers', () => {
  it('flags source risks from status, latest run and authorization', () => {
    expect(isSourceAbnormal(source({ status: 'needs_config' }))).toBe(true);
    expect(isSourceAbnormal(source({ last_run_status: 'partial_failed' }))).toBe(true);
    expect(isSourceAbnormal(source({ auth_required: true, auth_status: 'expired' }))).toBe(true);
    expect(isSourceAbnormal(source({}))).toBe(false);
  });

  it('counts only unresolved authorization work', () => {
    expect(sourceNeedsAuthorization(source({ auth_required: true, auth_status: 'pending_login' }))).toBe(true);
    expect(sourceNeedsAuthorization(source({ access_mode: 'authorized_account', auth_status: 'authorized' }))).toBe(false);
    expect(sourceNeedsAuthorization(source({ auth_required: false, auth_status: 'not_required' }))).toBe(false);
  });

  it('treats successful jobs with item failures as degraded', () => {
    const degraded = job({
      result: {
        items: [
          { source: 'ok' },
          { source: 'bad', error: 'SSL failed' },
        ],
      },
    });

    expect(getJobFailureCount(degraded)).toBe(1);
    expect(isJobDegraded(degraded)).toBe(true);
    expect(isJobDegraded(job({ status: 'partial_failed' }))).toBe(true);
  });

  it('sums hidden data quality queues for the workbench', () => {
    const summary = {
      pending_source_url_reviews: 2,
      pending_data_quality_reviews: 3,
      failed_wechat_links: 4,
      failed_attachments: 5,
    } as DashboardSummary;

    expect(pendingWorkbenchDataCount(summary)).toBe(14);
  });

  it('does not double count degraded jobs already represented in dashboard risks', () => {
    expect(operationalRiskCount({ abnormal_sources: 2, degraded_jobs: 1 }, [job({ status: 'partial_failed' })])).toBe(2);
  });
});
