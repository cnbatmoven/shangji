import { afterEach, describe, expect, it, vi } from 'vitest';

import {
  createJob,
  deleteSubscription,
  discoverOneSourceUrlReviewCandidate,
  discoverSourceUrlReviewCandidates,
  getRendererHealth,
  getScheduleSummary,
  getSchedulerWorkerStatus,
  listSourceUrlReviews,
  listTenders,
  listWechatMpDiscoveredSources,
  listWechatMpPublicLinks,
  runSchedulerTick,
  runSourceUrlReviews,
  syncWechatMpPublicSource,
  uploadWechatMpCsv,
} from './client';

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: vi.fn().mockResolvedValue(body),
    text: vi.fn().mockResolvedValue(typeof body === 'string' ? body : JSON.stringify(body)),
  } as unknown as Response;
}

function mockFetch(response: Response) {
  const fetchMock = vi.fn().mockResolvedValue(response);
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
});

describe('api client', () => {
  it('serializes tender search params and omits empty filters', async () => {
    const fetchMock = mockFetch(jsonResponse({ items: [], total: 0, page: 2, page_size: 10, aggregations: {} }));

    await listTenders({
      q: 'display',
      region_name: '',
      category: undefined,
      created_from: '2026-05-12T16:00:00.000Z',
      created_to: '2026-05-13T16:00:00.000Z',
      scope: 'raw',
      favorite_only: true,
      page: 2,
      page_size: 10,
    });

    const [path] = fetchMock.mock.calls[0];
    const url = new URL(path as string, 'http://localhost');

    expect(url.pathname).toBe('/api/v1/search/tenders');
    expect(url.searchParams.get('q')).toBe('display');
    expect(url.searchParams.get('favorite_only')).toBe('true');
    expect(url.searchParams.get('created_from')).toBe('2026-05-12T16:00:00.000Z');
    expect(url.searchParams.get('created_to')).toBe('2026-05-13T16:00:00.000Z');
    expect(url.searchParams.get('scope')).toBe('raw');
    expect(url.searchParams.get('page')).toBe('2');
    expect(url.searchParams.get('page_size')).toBe('10');
    expect(url.searchParams.has('region_name')).toBe(false);
    expect(url.searchParams.has('category')).toBe(false);
  });

  it('sends JSON payloads for job creation', async () => {
    const fetchMock = mockFetch(jsonResponse({ id: 'job-1', kind: 'collector', status: 'pending' }));

    await createJob({ kind: 'collector', source: 'public', pages: 1, limit: 20 });

    const [path, init] = fetchMock.mock.calls[0];

    expect(path).toBe('/api/v1/jobs');
    expect(init).toMatchObject({ method: 'POST' });
    expect(JSON.parse((init as RequestInit).body as string)).toEqual({
      kind: 'collector',
      source: 'public',
      pages: 1,
      limit: 20,
    });
  });

  it('adds the internal bearer token when configured', async () => {
    vi.stubEnv('VITE_INTERNAL_API_TOKEN', 'secret-token');
    const fetchMock = mockFetch(jsonResponse({ id: 'job-1', kind: 'collector', status: 'pending' }));

    await createJob({ kind: 'collector', source: 'public', pages: 1, limit: 20 });

    const [, init] = fetchMock.mock.calls[0];
    expect((init as RequestInit).headers).toMatchObject({
      Authorization: 'Bearer secret-token',
    });
  });

  it('returns undefined for 204 responses', async () => {
    mockFetch(jsonResponse('', 204));

    await expect(deleteSubscription('sub-1')).resolves.toBeUndefined();
  });

  it('sends JSON payloads for WeChat public source sync', async () => {
    const fetchMock = mockFetch(jsonResponse({ total: 2, ingested: 1, duplicates: 0, failed: 1, items: [] }));

    await syncWechatMpPublicSource('source-1', {
      statuses: ['pending', 'failed'],
      include_ingested: false,
      limit: 200,
      fetch_timeout_seconds: 20,
    });

    const [path, init] = fetchMock.mock.calls[0];

    expect(path).toBe('/api/v1/wechat-mp/public-sources/source-1/sync');
    expect(init).toMatchObject({ method: 'POST' });
    expect(JSON.parse((init as RequestInit).body as string)).toEqual({
      statuses: ['pending', 'failed'],
      include_ingested: false,
      limit: 200,
      fetch_timeout_seconds: 20,
    });
  });

  it('sends render queue filters for source URL review runs', async () => {
    const fetchMock = mockFetch(
      jsonResponse({ scanned: 1, valid: 0, needs_render: 1, needs_review: 0, invalid_source_url: 0, items: [] }),
    );

    await runSourceUrlReviews({
      limit: 30,
      render_js: true,
      status: 'needs_render',
      review_status: 'pending',
    });

    const [path, init] = fetchMock.mock.calls[0];

    expect(path).toBe('/api/v1/maintenance/source-url-reviews/run');
    expect(init).toMatchObject({ method: 'POST' });
    expect(JSON.parse((init as RequestInit).body as string)).toEqual({
      limit: 30,
      render_js: true,
      status: 'needs_render',
      review_status: 'pending',
    });
  });

  it('serializes server pagination for source URL review lists', async () => {
    const fetchMock = mockFetch(
      jsonResponse({ items: [], total: 632, page: 4, page_size: 50, summary: { pending: 632 } }),
    );

    await listSourceUrlReviews({
      review_status: 'pending',
      page: 4,
      page_size: 50,
    });

    const [path] = fetchMock.mock.calls[0];
    const url = new URL(path as string, 'http://localhost');

    expect(url.pathname).toBe('/api/v1/maintenance/source-url-reviews');
    expect(url.searchParams.get('review_status')).toBe('pending');
    expect(url.searchParams.get('page')).toBe('4');
    expect(url.searchParams.get('page_size')).toBe('50');
  });

  it('sends candidate discovery payloads for source URL reviews', async () => {
    const fetchMock = mockFetch(jsonResponse({ scanned: 1, with_candidates: 1, no_candidates: 0, items: [] }));

    await discoverSourceUrlReviewCandidates({
      limit: 20,
      status: 'invalid_source_url',
      review_status: 'pending',
    });

    const [path, init] = fetchMock.mock.calls[0];

    expect(path).toBe('/api/v1/maintenance/source-url-reviews/discover-candidates');
    expect(init).toMatchObject({ method: 'POST' });
    expect(JSON.parse((init as RequestInit).body as string)).toEqual({
      limit: 20,
      status: 'invalid_source_url',
      review_status: 'pending',
    });
  });

  it('uses the single-review candidate discovery endpoint', async () => {
    const fetchMock = mockFetch(jsonResponse({ id: 'review-1', candidates: [] }));

    await discoverOneSourceUrlReviewCandidate('review-1');

    const [path, init] = fetchMock.mock.calls[0];

    expect(path).toBe('/api/v1/maintenance/source-url-reviews/review-1/discover-candidates');
    expect(init).toMatchObject({ method: 'POST' });
  });

  it('serializes server pagination for WeChat public article links', async () => {
    const fetchMock = mockFetch(jsonResponse({ items: [], total: 241, page: 3, page_size: 50 }));

    await listWechatMpPublicLinks({
      status: 'failed',
      page: 3,
      page_size: 50,
    });

    const [path] = fetchMock.mock.calls[0];
    const url = new URL(path as string, 'http://localhost');

    expect(url.pathname).toBe('/api/v1/wechat-mp/public-links');
    expect(url.searchParams.get('status')).toBe('failed');
    expect(url.searchParams.get('page')).toBe('3');
    expect(url.searchParams.get('page_size')).toBe('50');
  });

  it('serializes server pagination for WeChat discovered source candidates', async () => {
    const fetchMock = mockFetch(jsonResponse({ items: [], total: 121, page: 2, page_size: 20 }));

    await listWechatMpDiscoveredSources({
      status: 'pending_review',
      page: 2,
      page_size: 20,
    });

    const [path] = fetchMock.mock.calls[0];
    const url = new URL(path as string, 'http://localhost');

    expect(url.pathname).toBe('/api/v1/wechat-mp/discovered-sources');
    expect(url.searchParams.get('status')).toBe('pending_review');
    expect(url.searchParams.get('page')).toBe('2');
    expect(url.searchParams.get('page_size')).toBe('20');
  });

  it('throws response text for failed requests', async () => {
    mockFetch(jsonResponse('invalid schedule', 422));

    await expect(runSchedulerTick()).rejects.toThrow('invalid schedule');
  });

  it('throws backend detail text for JSON error responses', async () => {
    mockFetch(jsonResponse({ detail: 'interval schedule requires interval_minutes' }, 422));

    await expect(runSchedulerTick()).rejects.toThrow('interval schedule requires interval_minutes');
  });

  it('loads scheduler worker status from the exact health endpoint', async () => {
    const fetchMock = mockFetch(
      jsonResponse({
        status: 'ok',
        is_stale: false,
        stale_after_seconds: 180,
        last_tick_created: 1,
        last_tick_retried: 0,
        last_tick_refreshed: 2,
        message: 'ok',
      }),
    );

    await getSchedulerWorkerStatus();

    const [path] = fetchMock.mock.calls[0];
    expect(path).toBe('/api/v1/schedules/worker-status');
  });

  it('loads renderer health from the runtime health endpoint', async () => {
    const fetchMock = mockFetch(jsonResponse({ status: 'disabled', enabled: false }));

    await getRendererHealth();

    const [path] = fetchMock.mock.calls[0];
    expect(path).toBe('/api/v1/health/renderer');
  });

  it('loads schedule summary from the exact observability endpoint', async () => {
    const fetchMock = mockFetch(
      jsonResponse({
        total: 5,
        active: 4,
        paused: 1,
        due_now: 2,
        running: 1,
        failed: 1,
        recent_total: 10,
        recent_success: 9,
        recent_failed: 1,
        recent_success_rate: 90,
      }),
    );

    await getScheduleSummary();

    const [path] = fetchMock.mock.calls[0];
    expect(path).toBe('/api/v1/schedules/summary');
  });

  it('adds the internal bearer token for CSV uploads without forcing JSON content type', async () => {
    vi.stubEnv('VITE_INTERNAL_API_TOKEN', 'secret-token');
    const fetchMock = mockFetch(jsonResponse({ path: 'data/wechat-mp/articles.csv' }));

    await uploadWechatMpCsv(new File(['url,title\n'], 'articles.csv', { type: 'text/csv' }));

    const [, init] = fetchMock.mock.calls[0];
    expect((init as RequestInit).headers).toEqual({
      Authorization: 'Bearer secret-token',
    });
    expect((init as RequestInit).body).toBeInstanceOf(FormData);
  });

  it('formats JSON errors for CSV uploads', async () => {
    mockFetch(jsonResponse({ detail: 'CSV file exceeds 10 bytes' }, 413));

    await expect(uploadWechatMpCsv(new File(['url,title\n'], 'articles.csv'))).rejects.toThrow(
      'CSV file exceeds 10 bytes',
    );
  });
});
