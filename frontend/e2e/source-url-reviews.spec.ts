import { expect, test } from '@playwright/test';

const candidate = {
  url: 'https://source.example.com/tender/detail?id=ABC-2026-001',
  final_url: 'https://source.example.com/tender/detail?id=ABC-2026-001',
  label: '真实公告详情',
  score: 96,
  validation_status: 'accepted',
  validation_error: undefined,
  is_attachment: false,
  evidence: {
    project_number_match: true,
    content_meaningful: true,
  },
};

const review = {
  id: 'review-1',
  tender_id: 'tender-1',
  source_id: 'source-1',
  source_name: '广东省公共资源交易平台',
  tender_title: '广东移动2026年工程施工公告',
  source_url: 'https://ygp.gdzwfw.gov.cn/ggzy-portal/#/44/index',
  final_url: undefined,
  page_title: '广东省公共资源交易平台',
  status: 'needs_render',
  review_status: 'pending',
  reason: '入口链接疑似跳转到列表页，需要浏览器渲染定位详情页',
  evidence: {
    page_type: 'list',
    title_match_score: 0.31,
    content_length: 0,
  },
  candidates: [],
  checked_count: 1,
  checked_at: '2026-05-14T02:00:00.000Z',
  resolved_by: undefined,
  resolved_at: undefined,
  resolution_note: undefined,
  created_at: '2026-05-14T02:00:00.000Z',
  updated_at: '2026-05-14T02:00:00.000Z',
};

test.beforeEach(async ({ page }) => {
  await page.route('**/api/v1/**', async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname;

    if (path === '/api/v1/health/renderer') {
      await route.fulfill({
        json: {
          status: 'ok',
          enabled: true,
          node_found: true,
          script_exists: true,
        },
      });
      return;
    }

    if (path === '/api/v1/maintenance/source-url-reviews') {
      const pageNumber = Number(url.searchParams.get('page') || 1);
      const pageSize = Number(url.searchParams.get('page_size') || 20);
      await route.fulfill({
        json: {
          items: [review],
          total: 632,
          page: pageNumber,
          page_size: pageSize,
          summary: {
            total: 632,
            needs_render: 122,
            needs_review: 386,
            invalid_source_url: 125,
            pending: 632,
          },
        },
      });
      return;
    }

    if (path === '/api/v1/jobs') {
      await route.fulfill({
        status: 202,
        json: {
          id: 'job-source-review',
          kind: 'source_url_review',
          status: 'pending',
          pages: 1,
          limit: 20,
          params: route.request().postDataJSON(),
          created_at: '2026-05-14T03:00:00.000Z',
          updated_at: '2026-05-14T03:00:00.000Z',
        },
      });
      return;
    }

    if (path === '/api/v1/maintenance/source-url-reviews/review-1/discover-candidates') {
      await route.fulfill({
        json: {
          ...review,
          status: 'needs_review',
          reason: '已定位 1 个候选源公告，等待人工选择确认',
          candidates: [candidate],
          evidence: {
            ...review.evidence,
            source_url_candidates: [candidate],
          },
        },
      });
      return;
    }

    if (path === '/api/v1/maintenance/source-url-reviews/review-1/resolve') {
      const payload = route.request().postDataJSON() as Record<string, unknown>;
      const selectedUrl = String(payload.manual_source_url || review.source_url);
      await route.fulfill({
        json: {
          ...review,
          source_url: selectedUrl,
          final_url: selectedUrl,
          status: 'valid',
          review_status: payload.review_status || 'resolved',
          resolved_by: payload.resolved_by || '数据运营',
          resolved_at: '2026-05-14T03:00:00.000Z',
          resolution_note: payload.note || '',
          candidates: [candidate],
        },
      });
      return;
    }

    await route.fulfill({ status: 404, json: { detail: `Unhandled test API route: ${path}` } });
  });
});

test('source URL review page queues pending browser-render work as a background job', async ({ page }) => {
  let jobPayload: Record<string, unknown> | undefined;

  await page.route('**/api/v1/jobs', async (route) => {
    jobPayload = route.request().postDataJSON() as Record<string, unknown>;
    await route.fallback();
  });

  await page.goto('/?view=source-reviews');

  await expect(page.getByTestId('source-review-page')).toBeVisible();
  await expect(page.getByTestId('source-review-table')).toContainText('广东移动2026年工程施工公告');

  await page.getByTestId('queue-render-reviews').click();

  await expect.poll(() => jobPayload).toMatchObject({
    kind: 'source_url_review',
    pages: 1,
    params: {
      render_js: true,
      status: 'needs_render',
      review_status: 'pending',
    },
  });
  expect(Number(jobPayload?.limit)).toBeGreaterThan(0);
});

test('source URL review page uses server pagination for the full pending queue', async ({ page }) => {
  const requestedPages: number[] = [];

  page.on('request', (request) => {
    const url = new URL(request.url());
    if (url.pathname === '/api/v1/maintenance/source-url-reviews') {
      requestedPages.push(Number(url.searchParams.get('page') || 1));
    }
  });

  await page.goto('/?view=source-reviews');

  await expect(page.locator('.ant-pagination-total-text')).toContainText('632');
  await page.locator('.ant-pagination-item-2').click();

  await expect.poll(() => requestedPages).toContain(2);
});

test('source URL review page discovers candidates and writes back the selected detail URL', async ({ page }) => {
  let resolvePayload: Record<string, unknown> | undefined;

  await page.route('**/api/v1/maintenance/source-url-reviews/review-1/resolve', async (route) => {
    resolvePayload = route.request().postDataJSON() as Record<string, unknown>;
    await route.fallback();
  });

  await page.goto('/?view=source-reviews');

  await page.getByLabel('查看证据').click();
  await page.getByRole('button', { name: '重新寻源' }).click();
  await expect(page.getByRole('link', { name: '真实公告详情' })).toBeVisible();
  await page.getByRole('button', { name: '选择' }).click();

  await expect.poll(() => resolvePayload).toMatchObject({
    review_status: 'resolved',
    resolved_by: '数据运营',
    manual_source_url: candidate.url,
  });
});
