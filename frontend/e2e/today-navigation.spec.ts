import { expect, test } from '@playwright/test';

const todayTender = {
  id: 'tender-today-1',
  source_id: 'source-1',
  source_name: 'Fixture Source',
  source_url: 'https://source.example.com/notices/tender-today-1',
  title: 'Today confirmed procurement notice',
  announcement_type: 'procurement_notice',
  procurement_method: 'open',
  buyer_name: 'Example Buyer',
  agency_name: 'Example Agency',
  region_name: 'Shanghai',
  industry_tags: ['display'],
  keywords: ['display'],
  budget_amount: undefined,
  currency: 'CNY',
  publish_time: '2026-05-13T02:00:00.000Z',
  bid_deadline: '2026-05-30T10:00:00.000Z',
  status: 'open',
  business_category: 'engineering',
  category_confidence: 0.92,
  category_reason: 'fixture',
  category_source: 'rules',
  category_model: undefined,
  category_classified_at: '2026-05-13T02:00:00.000Z',
  raw_content: 'raw',
  normalized_text: 'confirmed source url fixture',
  content_hash: 'hash-today-1',
  project_key: 'project-today-1',
  created_at: '2026-05-13T02:00:00.000Z',
  updated_at: '2026-05-13T02:00:00.000Z',
};

const dashboardSummary = {
  today_new_tenders: 3,
  active_opportunities: 1,
  source_online_rate: 100,
  abnormal_sources: 0,
  degraded_jobs: 0,
  recent_job_total: 0,
  recent_job_failed: 0,
  recent_job_success_rate: 100,
  pending_source_url_reviews: 0,
  source_url_needs_render: 0,
  pending_data_quality_reviews: 0,
  failed_wechat_links: 0,
  failed_attachments: 0,
  total_tenders: 9,
  total_sources: 2,
  active_subscriptions: 1,
  source_type_distribution: [],
  industry_distribution: [],
  region_distribution: [],
  recent_tenders: [todayTender],
};

test.beforeEach(async ({ page }) => {
  await page.route('**/api/v1/**', async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname;

    if (path === '/api/v1/dashboard/summary') {
      await route.fulfill({ json: dashboardSummary });
      return;
    }

    if (path === '/api/v1/search/tenders') {
      await route.fulfill({
        json: {
          items: [todayTender, { ...todayTender, id: 'tender-today-2', title: 'Second today notice' }, { ...todayTender, id: 'tender-today-3', title: 'Third today notice' }],
          total: 3,
          page: Number(url.searchParams.get('page') || 1),
          page_size: Number(url.searchParams.get('page_size') || 20),
          aggregations: {},
        },
      });
      return;
    }

    if (path === '/api/v1/opportunities') {
      await route.fulfill({ json: { items: [], total: 0, page: 1, page_size: 40 } });
      return;
    }

    if (path === '/api/v1/sources') {
      await route.fulfill({ json: [] });
      return;
    }

    if (path === '/api/v1/jobs') {
      await route.fulfill({ json: { items: [] } });
      return;
    }

    await route.fulfill({ status: 404, json: { detail: `Unhandled test API route: ${path}` } });
  });
});

test('workbench today card opens an exact today tender filter and browser back returns in-app', async ({ page }) => {
  let todaySearchUrl: URL | undefined;
  await page.route('**/api/v1/search/tenders**', async (route) => {
    todaySearchUrl = new URL(route.request().url());
    await route.fallback();
  });

  await page.goto('/?view=workbench');

  await expect(page.getByTestId('workbench-today-card')).toContainText('3');
  await page.getByTestId('workbench-today-card').click();

  await expect(page).toHaveURL(/view=tenders/);
  await expect(page).toHaveURL(/preset=today/);
  await expect(page.getByTestId('tender-workspace-summary')).toContainText('3');
  expect(todaySearchUrl?.searchParams.get('created_from')).toBeTruthy();
  expect(todaySearchUrl?.searchParams.get('created_to')).toBeTruthy();
  expect(todaySearchUrl?.searchParams.get('scope')).toBe('all');

  await page.goBack();

  await expect(page).toHaveURL(/view=workbench/);
  await expect(page.getByTestId('workbench-today-card')).toBeVisible();
});

test('dashboard today card uses the same exact filter and returns to dashboard', async ({ page }) => {
  let todaySearchUrl: URL | undefined;
  await page.route('**/api/v1/search/tenders**', async (route) => {
    todaySearchUrl = new URL(route.request().url());
    await route.fallback();
  });

  await page.goto('/?view=dashboard');

  await expect(page.getByTestId('dashboard-today-card')).toContainText('3');
  await page.getByTestId('dashboard-today-card').click();

  await expect(page).toHaveURL(/view=tenders/);
  await expect(page).toHaveURL(/preset=today/);
  await expect(page.getByTestId('tender-workspace-summary')).toContainText('3');
  expect(todaySearchUrl?.searchParams.get('created_from')).toBeTruthy();
  expect(todaySearchUrl?.searchParams.get('created_to')).toBeTruthy();
  expect(todaySearchUrl?.searchParams.get('scope')).toBe('all');

  await page.goBack();

  await expect(page).toHaveURL(/view=dashboard/);
  await expect(page.getByTestId('dashboard-today-card')).toBeVisible();
});
