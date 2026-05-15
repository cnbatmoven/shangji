import { Buffer } from 'node:buffer';
import { expect, test } from '@playwright/test';

const originalNoticeUrl = 'https://source.example.com/notices/ABC-2026-001';
const articleUrl = 'https://mp.weixin.qq.com/s/e2e-article';

const configResponse = {
  config_exists: true,
  config_path: 'config/wechat-mp-sources.json',
  api_base_url: 'http://127.0.0.1:8010/api/v1',
  default_since_days: 2,
  accounts: [],
};

const importedItem = {
  input_url: articleUrl,
  status: 'ingested',
  link_id: 'link-1',
  account_name: 'Tender Intel MP',
  title: 'Original source detail from WeChat article',
  tender_id: 'tender-1',
  source_url: originalNoticeUrl,
  original_notice_url: originalNoticeUrl,
  original_links: [originalNoticeUrl],
  quality_status: 'confirmed_original',
  quality_reason: '已定位并入库原公告详情页',
  candidate_count: 1,
  accepted_candidate_count: 1,
  candidates: [
    {
      id: 'candidate-1',
      article_link_id: 'link-1',
      url: originalNoticeUrl,
      final_url: originalNoticeUrl,
      label: 'official detail',
      score: 0.96,
      is_attachment: false,
      notice_detail_validated: true,
      validation_status: 'accepted',
      validation_error: '',
      evidence: { title_match_score: 0.92 },
      candidate_order: 1,
    },
  ],
  source_lookup_url: 'https://www.baidu.com/s?wd=ABC-2026-001',
  attachment_count: 0,
  project_number: 'ABC-2026-001',
};

const discoveredCandidate = {
  id: 'candidate-source-1',
  source_key: 'source-key-1',
  source_name: 'Fixture Official Procurement',
  source_type: 'public',
  access_mode: 'public_web',
  base_url: 'https://source.example.com/notices',
  domain: 'source.example.com',
  status: 'pending_review',
  confidence: 92,
  discovered_count: 3,
  sample_title: 'Original source detail from WeChat article',
  sample_project_number: 'ABC-2026-001',
  sample_buyer_name: 'Fixture Buyer',
  evidence: {},
  first_seen_at: '2026-05-14T00:00:00.000Z',
  last_seen_at: '2026-05-14T00:00:00.000Z',
  created_at: '2026-05-14T00:00:00.000Z',
  updated_at: '2026-05-14T00:00:00.000Z',
};

test.beforeEach(async ({ page }) => {
  await page.route('**/api/v1/**', async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname;

    if (path === '/api/v1/wechat-mp/config' && route.request().method() === 'GET') {
      await route.fulfill({ json: configResponse });
      return;
    }

    if (path === '/api/v1/wechat-mp/upload-csv' && route.request().method() === 'POST') {
      await route.fulfill({ json: { path: 'data/wechat-mp/e2e-upload.csv' } });
      return;
    }

    if (path === '/api/v1/wechat-mp/import-public-links' && route.request().method() === 'POST') {
      await route.fulfill({
        json: {
          total: 1,
          ingested: 1,
          duplicates: 0,
          failed: 0,
          items: [importedItem],
        },
      });
      return;
    }

    if (path === '/api/v1/wechat-mp/discovered-sources') {
      const pageNumber = Number(url.searchParams.get('page') || 1);
      const pageSize = Number(url.searchParams.get('page_size') || 20);
      await route.fulfill({
        json: {
          items: [discoveredCandidate],
          total: 121,
          page: pageNumber,
          page_size: pageSize,
        },
      });
      return;
    }

    if (path === '/api/v1/wechat-mp/public-links') {
      const pageNumber = Number(url.searchParams.get('page') || 1);
      const pageSize = Number(url.searchParams.get('page_size') || 20);
      await route.fulfill({
        json: {
          items: [
            {
              id: 'link-1',
              source_id: 'source-1',
              tender_id: 'tender-1',
              article_url: articleUrl,
              account_name: 'Tender Intel MP',
              title: importedItem.title,
              status: 'ingested',
              original_notice_url: originalNoticeUrl,
              source_lookup_url: importedItem.source_lookup_url,
              quality_status: importedItem.quality_status,
              quality_reason: importedItem.quality_reason,
              candidate_count: importedItem.candidate_count,
              accepted_candidate_count: importedItem.accepted_candidate_count,
              candidates: importedItem.candidates,
              project_number: importedItem.project_number,
              attachment_count: 0,
              retry_count: 0,
              created_at: '2026-05-14T00:00:00.000Z',
              updated_at: '2026-05-14T00:00:00.000Z',
            },
          ],
          total: 241,
          page: pageNumber,
          page_size: pageSize,
        },
      });
      return;
    }

    await route.fulfill({ status: 404, json: { detail: `Unhandled test API route: ${path}` } });
  });
});

test('WeChat MP page uploads CSV and imports article links with original notice evidence', async ({ page }) => {
  let importPayload: Record<string, unknown> | undefined;
  await page.route('**/api/v1/wechat-mp/import-public-links', async (route) => {
    importPayload = route.request().postDataJSON() as Record<string, unknown>;
    await route.fallback();
  });

  await page.goto('/?view=wechat-mp');

  await expect(page.getByTestId('wechat-mp-page')).toBeVisible();

  await page.locator('input[type="file"]').first().setInputFiles({
    name: 'articles.csv',
    mimeType: 'text/csv',
    buffer: Buffer.from('url,title\nhttps://mp.weixin.qq.com/s/e2e-article,fixture\n'),
  });
  await expect(page.locator('input[value="data/wechat-mp/e2e-upload.csv"]')).toBeVisible();

  await page.getByTestId('wechat-public-links-textarea').fill(articleUrl);
  await page.getByTestId('wechat-import-public-links').click();

  await expect(page.getByTestId('wechat-public-import-table')).toContainText('Original source detail from WeChat article');
  await expect(page.getByTestId('wechat-public-import-table')).toContainText('已确认原公告');
  await expect(page.getByTestId('wechat-public-import-table')).toContainText('ABC-2026-001');
  await expect(page.getByTestId('wechat-link-pool-table')).toContainText('Original source detail from WeChat article');
  expect(importPayload?.links).toEqual([articleUrl]);
  expect(importPayload?.auto_detect_account).toBe(true);
});

test('WeChat MP page uses server pagination for source candidates and article link pool', async ({ page }) => {
  const requested = {
    discovered: [] as number[],
    links: [] as number[],
  };

  page.on('request', (request) => {
    const url = new URL(request.url());
    if (url.pathname === '/api/v1/wechat-mp/discovered-sources') {
      requested.discovered.push(Number(url.searchParams.get('page') || 1));
    }
    if (url.pathname === '/api/v1/wechat-mp/public-links') {
      requested.links.push(Number(url.searchParams.get('page') || 1));
    }
  });

  await page.goto('/?view=wechat-mp');
  await expect(page.getByTestId('wechat-mp-page')).toBeVisible();

  const discoveredTable = page.locator('.wechat-discovered-table');
  await discoveredTable.scrollIntoViewIfNeeded();
  await expect(discoveredTable).toContainText('Fixture Official Procurement');
  await expect(discoveredTable.locator('.ant-pagination-total-text')).toContainText('121');
  await Promise.all([
    page.waitForResponse((response) => {
      if (!response.url().includes('/api/v1/wechat-mp/discovered-sources')) return false;
      return new URL(response.url()).searchParams.get('page') === '2';
    }),
    discoveredTable.locator('.ant-pagination-item-2').click(),
  ]);

  const linkPoolTable = page.locator('.wechat-link-pool-table');
  await linkPoolTable.scrollIntoViewIfNeeded();
  await expect(linkPoolTable.locator('.ant-pagination-total-text')).toContainText('241');
  await Promise.all([
    page.waitForResponse((response) => {
      if (!response.url().includes('/api/v1/wechat-mp/public-links')) return false;
      return new URL(response.url()).searchParams.get('page') === '2';
    }),
    linkPoolTable.locator('.ant-pagination-item-2').click(),
  ]);

  expect(requested.discovered).toContain(2);
  expect(requested.links).toContain(2);
});
