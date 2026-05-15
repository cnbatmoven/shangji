import { expect, type Page, test } from '@playwright/test';

const baseSchedule = {
  id: 'schedule-1',
  name: '每日同步公开源',
  kind: 'collector',
  source: 'public',
  pages: 1,
  limit: 20,
  params: {},
  status: 'active',
  schedule_type: 'daily',
  daily_time: '07:30',
  timezone: 'Asia/Shanghai',
  max_retries: 1,
  retry_count: 0,
  next_run_at: '2026-05-14T07:30:00+08:00',
  last_run_at: '2026-05-13T07:30:00+08:00',
  last_job_id: 'job-1',
  last_status: 'success',
  last_error: undefined,
  created_at: '2026-05-13T00:00:00Z',
  updated_at: '2026-05-13T00:00:00Z',
};

const schedules = [
  baseSchedule,
  { ...baseSchedule, id: 'schedule-2', name: '每日同步微信公众号', kind: 'wechat_mp', source: undefined, daily_time: '08:30' },
  { ...baseSchedule, id: 'schedule-3', name: '每日附件归档', kind: 'attachment_archive', source: undefined, daily_time: '21:30' },
  { ...baseSchedule, id: 'schedule-4', name: '每晚重建 OpenSearch 索引', kind: 'opensearch_reindex', source: undefined, daily_time: '23:30' },
  {
    ...baseSchedule,
    id: 'schedule-5',
    name: '每日同步商业可见',
    source: 'commercial_visible',
    daily_time: '08:00',
    last_status: 'failed',
    last_error: 'fixture failure for compact layout',
  },
];

test.beforeEach(async ({ page }) => {
  await page.route('**/api/v1/**', async (route) => {
    const url = new URL(route.request().url());

    if (url.pathname === '/api/v1/schedules') {
      await route.fulfill({ json: { items: schedules } });
      return;
    }

    if (url.pathname === '/api/v1/schedules/summary') {
      await route.fulfill({
        json: {
          total: 5,
          active: 5,
          paused: 0,
          due_now: 1,
          running: 0,
          failed: 1,
          recent_total: 5,
          recent_success: 4,
          recent_failed: 1,
          recent_success_rate: 80,
          next_run_at: '2026-05-14T08:00:00+08:00',
        },
      });
      return;
    }

    if (url.pathname.endsWith('/logs')) {
      await route.fulfill({ json: { items: [] } });
      return;
    }

    await route.fulfill({ status: 404, json: { detail: `Unhandled test API route: ${url.pathname}` } });
  });
});

test('schedule table keeps actions inside the page on desktop and mobile', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/?view=schedules');
  await expect(page.locator('.schedule-table')).toBeVisible();
  await expect(page.getByText('fixture failure for compact layout')).toBeVisible();
  await expect(page.getByText('24h成功率 80%')).toBeVisible();
  await expectNoScheduleTableOverflow(page);

  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload({ waitUntil: 'networkidle' });
  await expect(page.locator('.schedule-table')).toBeVisible();
  await expectNoScheduleTableOverflow(page);

  await page.locator('button[aria-label="编辑"]').first().click();
  await expect(page.locator('.ant-drawer')).toBeVisible();
});

async function expectNoScheduleTableOverflow(page: Page) {
  const metrics = await page.evaluate(() => {
    const root = document.documentElement;
    const content = document.querySelector<HTMLElement>('.schedules-page .ant-table-content');
    const actionCells = [...document.querySelectorAll<HTMLElement>('.schedules-page tbody tr td:last-child')];

    return {
      documentOverflow: root.scrollWidth > root.clientWidth + 1,
      tableOverflow: content ? content.scrollWidth > content.clientWidth + 1 : true,
      fixedRightCount: document.querySelectorAll('.schedules-page .ant-table-cell-fix-right').length,
      actionCellOverflow: actionCells.some((cell) => cell.scrollWidth > cell.clientWidth + 1),
    };
  });

  expect(metrics.documentOverflow).toBe(false);
  expect(metrics.tableOverflow).toBe(false);
  expect(metrics.fixedRightCount).toBe(0);
  expect(metrics.actionCellOverflow).toBe(false);
}
