import { chromium } from 'playwright';

const KEYWORDS = [
  '\u516c\u544a',
  '\u62db\u6807',
  '\u91c7\u8d2d',
  '\u4e2d\u6807',
  '\u6210\u4ea4',
  '\u516c\u793a',
  '\u4ea4\u6613',
  '\u6bd4\u9009',
  '\u8be2\u4ef7',
  '\u78cb\u5546',
  '\u5bfb\u6e90',
  '\u7ade\u4ef7',
  '\u9879\u76ee',
  '\u5546\u673a',
  '\u62db\u5546',
  '\u62db\u52df',
  'RFP',
];

function parseArgs(argv) {
  const args = { _: [] };
  for (let index = 2; index < argv.length; index += 1) {
    const item = argv[index];
    if (!item.startsWith('--')) {
      args._.push(item);
      continue;
    }
    const key = item.slice(2);
    const next = argv[index + 1];
    if (!next || next.startsWith('--')) {
      args[key] = true;
      continue;
    }
    args[key] = next;
    index += 1;
  }
  return args;
}

async function autoScroll(page) {
  await page.evaluate(async () => {
    await new Promise((resolve) => {
      let total = 0;
      const step = 500;
      const timer = setInterval(() => {
        window.scrollBy(0, step);
        total += step;
        if (total >= Math.min(document.body.scrollHeight || 0, 4000)) {
          clearInterval(timer);
          window.scrollTo(0, 0);
          resolve();
        }
      }, 120);
    });
  });
}

async function launchBrowser(args) {
  const candidates = [];
  if (args.channel) {
    candidates.push({ channel: String(args.channel) });
  }
  candidates.push({});
  candidates.push({ channel: 'msedge' });
  candidates.push({ channel: 'chrome' });

  let lastError = null;
  for (const candidate of candidates) {
    try {
      return await chromium.launch({
        ...candidate,
        headless: true,
        args: ['--disable-dev-shm-usage', '--no-sandbox'],
      });
    } catch (error) {
      lastError = error;
    }
  }
  throw lastError || new Error('Unable to launch a Chromium browser');
}

function help() {
  console.log(`Usage:
  node scripts/rendered-public-page.mjs --url URL [--timeout-ms 30000] [--wait-ms 2000] [--limit 80] [--user-agent UA] [--channel msedge]
`);
}

async function main() {
  const args = parseArgs(process.argv);
  const url = String(args.url || args._[0] || '');
  if (!url || args.help) {
    help();
    return;
  }

  const timeoutMs = Number(args['timeout-ms'] || 30000);
  const waitMs = Number(args['wait-ms'] || 2000);
  const limit = Number(args.limit || 80);
  const userAgent = args['user-agent'] ? String(args['user-agent']) : undefined;

  const browser = await launchBrowser(args);

  try {
    const context = await browser.newContext({
      ignoreHTTPSErrors: true,
      userAgent,
      viewport: { width: 1366, height: 900 },
    });
    const page = await context.newPage();
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: timeoutMs });
    try {
      await page.waitForLoadState('networkidle', { timeout: Math.min(timeoutMs, 10000) });
    } catch {
      // Some portals keep polling; a short settle period is enough for visible lists.
    }
    if (waitMs > 0) {
      await page.waitForTimeout(waitMs);
    }
    await autoScroll(page);

    const snapshot = await page.evaluate(
      ({ keywords, limit: maxItems }) => {
        const clean = (value) => String(value || '').replace(/\s+/g, ' ').trim();
        const lines = (value) => String(value || '')
          .split(/\n+/)
          .map((line) => clean(line))
          .filter(Boolean);
        const hasKeyword = (value) => keywords.some((word) => String(value || '').includes(word));
        const hasDate = (value) => /\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{4}\u5e74\d{1,2}\u6708\d{1,2}\u65e5/.test(value);
        const isVisible = (element) => {
          const style = window.getComputedStyle(element);
          const rect = element.getBoundingClientRect();
          return style.visibility !== 'hidden'
            && style.display !== 'none'
            && rect.width > 0
            && rect.height > 0;
        };
        const absoluteUrl = (href) => {
          try {
            return new URL(href, window.location.href).toString();
          } catch {
            return '';
          }
        };
        const hashCode = (value) => {
          let hash = 0;
          for (let index = 0; index < value.length; index += 1) {
            hash = ((hash << 5) - hash) + value.charCodeAt(index);
            hash |= 0;
          }
          return Math.abs(hash).toString(36);
        };
        const isSyntheticItemUrl = (value) => /#item-[a-z0-9]+$/i.test(String(value || ''));
        const inferTitle = (text, fallback = '') => {
          const fieldTitle = String(text || '').match(/(?:标段名称|项目名称)[:：]\s*(.{4,140}?)(?:\s+(?:标段编号|项目编号|售标截止时间|截标\/开标时间|招标人|采购人)[:：]|$)/);
          if (fieldTitle) {
            return clean(fieldTitle[1]);
          }
          const afterDateTitle = clean(String(text || '')
            .replace(/^(招标公告|采购公告|寻源公告|询价公告|竞价公告|谈判采购公告|比选公告|磋商公告|中标结果公示|候选人公示|结果公示|异常公示|变更公告|成交公告)\s*[-—]{0,2}\s*/, '')
            .replace(/^查看更多\s*/, '')
            .replace(/^\d{2}[-/.]\d{2}\s+\d{4}\s+/, '')
            .replace(/发布日期[:：]\s*\d{4}[-/.]\d{1,2}[-/.]\d{1,2}(?:\s+\d{1,2}:\d{1,2}(?::\d{1,2})?)?\s*/, '')
            .replace(/截止日期[:：]\s*\d{4}[-/.]\d{1,2}[-/.]\d{1,2}(?:\s+\d{1,2}:\d{1,2}(?::\d{1,2})?)?\s*/, '')
            .split(/查看详情|距离截止时间还有|截止时间|发布时间|报名中|采购公司|所属品类|报名结束时间|截止至/)[0]);
          if (afterDateTitle.length >= 6 && afterDateTitle.length <= 140 && hasKeyword(afterDateTitle)) {
            return afterDateTitle;
          }
          const candidates = lines(text);
          const normalized = candidates.map((line) => clean(
            line
              .replace(/^(招标公告|采购公告|寻源公告|询价公告|竞价公告|谈判采购公告|比选公告|磋商公告|中标结果公示|候选人公示|结果公示|异常公示|变更公告|成交公告)\s*[-—]{0,2}\s*/, '')
              .replace(/^查看更多\s*/, '')
              .replace(/^\d{2}[-/.]\d{2}\s+\d{4}\s+/, '')
              .split(/\u53d1\u5e03\u6765\u6e90|\u62a5\u540d\u622a\u6b62\u65f6\u95f4|\u53d1\u5e03\u65f6\u95f4|\u622a\u6b62\u65f6\u95f4|标段名称|标段编号|项目名称|项目编号|查看详情|发布日期|截止日期|距离截止时间还有|报名中|采购公司|所属品类|报名结束时间|截止至/)[0],
          ));
          const preferred = normalized.find((line) => line.length >= 6 && line.length <= 140 && hasKeyword(line) && !/^\d{4}[-/.]/.test(line));
          if (preferred) return preferred;
          const nonMeta = normalized.find((line) => line.length >= 6 && line.length <= 140 && !/^(更多|首页|登录|注册|查看|详情)$/.test(line));
          return nonMeta || clean(fallback).slice(0, 140);
        };
        const output = [];
        const seen = new Set();
        const add = (candidate) => {
          const text = clean(candidate.list_text || candidate.title || '');
          const title = inferTitle(candidate.title || text, text);
          if (!title || title.length < 4 || title.length > 180) return;
          if (/^(如何成为|供应商注册|资质评估|准入评估|签约入驻|快速链接|使用手册|常见问题)/.test(title)) return;
          if (/^\d+\s+采购公告发布次数/.test(title)) return;
          if (/系统满意度调研|停机维护|合规红线|数字化能力及电子数据交互需求/.test(title)) return;
          const markerCount = (text.match(/\u53d1\u5e03\u6765\u6e90|\u62a5\u540d\u622a\u6b62\u65f6\u95f4|\u53d1\u5e03\u65f6\u95f4|\u622a\u6b62\u65f6\u95f4/g) || []).length;
          if (markerCount > 2 && text.length > 160) return;
          if (!hasKeyword(`${title} ${text}`)) return;
          if (!hasDate(text) && text.length < 16) return;
          const url = clean(candidate.url || '');
          if (!url || isSyntheticItemUrl(url)) return;
          const key = `${url}|${title}`;
          if (seen.has(key)) return;
          seen.add(key);
          output.push({
            title,
            url,
            list_text: text.slice(0, 1200),
          });
        };

        document.querySelectorAll('a[href]').forEach((anchor) => {
          if (!isVisible(anchor)) return;
          const text = clean(anchor.innerText || anchor.textContent || anchor.getAttribute('title') || '');
          const href = anchor.getAttribute('href') || '';
          if (!text || href.startsWith('javascript:') || href.startsWith('mailto:')) return;
          add({
            title: anchor.getAttribute('title') || text,
            url: absoluteUrl(href),
            list_text: text,
          });
        });

        const selectors = [
          'tr',
          'li',
          '[role="row"]',
          '[role="listitem"]',
          '.ant-list-item',
          '.el-table__row',
          '.el-card',
          '.notice',
          '.tender',
          '.bid',
          '.project',
          '.list-item',
          '.item',
          '[class*="notice"]',
          '[class*="Notice"]',
          '[class*="tender"]',
          '[class*="Tender"]',
          '[class*="bid"]',
          '[class*="Bid"]',
          '[class*="project"]',
          '[class*="Project"]',
        ];
        document.querySelectorAll(selectors.join(',')).forEach((element) => {
          if (!isVisible(element)) return;
          const text = clean(element.innerText || element.textContent || '');
          if (text.length < 12 || text.length > 900 || !hasKeyword(text)) return;
          const link = element.closest('a[href]') || element.querySelector('a[href]');
          const href = link ? absoluteUrl(link.getAttribute('href') || '') : '';
          add({
            title: inferTitle(text),
            url: href,
            list_text: text,
          });
        });

        const bodyText = clean(document.body?.innerText || '');
        const regexExtractors = [
          /((?:[A-Z]-)?RFP\d{5,}[-_－—][^。；;]{4,160}?)(?=\s+距离截止时间还有|\s+发布单位|\s+发布时间|$)/g,
          /(\d{2}[-/.]\d{2}\s+\d{4}\s+[^。；;]{4,180}?截止至[:：]\s*\d{4}[-/.]\d{1,2}[-/.]\d{1,2}(?:\s+\d{1,2}:\d{1,2}(?::\d{1,2})?)?)/g,
          /(【[^】]{2,20}采购】\s*[^。；;]{4,180}?报名中[^。；;]{0,240}?响应报价截止时间[:：]\s*\d{4}[-/.]\d{1,2}[-/.]\d{1,2}(?:\s+\d{1,2}:\d{1,2}(?::\d{1,2})?)?)/g,
          /([^。；;]{4,160}?(?:寻源招募|公开寻源公告|寻源公告|招募公告|采购项目|回收项目))\s+所属品类[:：][^。；;]{0,260}?报名结束时间[:：]\s*\d{4}[-/.]\d{1,2}[-/.]\d{1,2}/g,
        ];
        regexExtractors.forEach((pattern) => {
          for (const match of bodyText.matchAll(pattern)) {
            const text = clean(match[0]);
            add({
              title: inferTitle(match[1] || text, text),
              url: '',
              list_text: text.slice(0, 1200),
            });
          }
        });
        const segmentPattern = /(?=(?<![\u4e00-\u9fff])(?:招标公告|采购公告|寻源公告|询价公告|竞价公告|谈判采购公告|比选公告|磋商公告|中标结果公示|候选人公示|结果公示|异常公示|变更公告|成交公告)(?:\s*[-—]{1,2}|\s+))/g;
        bodyText.split(segmentPattern).forEach((segment) => {
          const text = clean(segment);
          if (text.length < 20 || !hasKeyword(text)) return;
          if (!hasDate(text) && !/(标段编号|项目编号|招标人|采购人|截止日期|发布日期|发布时间)/.test(text)) return;
          const head = clean(text.slice(0, 260));
          const title = inferTitle(
            head
              .replace(/^(招标公告|采购公告|寻源公告|询价公告|竞价公告|谈判采购公告|比选公告|磋商公告|中标结果公示|候选人公示|结果公示|异常公示|变更公告|成交公告)\s*[-—]{0,2}\s*/, '')
              .replace(/^查看更多\s*/, ''),
            head,
          );
          if (!title) return;
          if (/^(首页|登录|注册|通知公告|供应商新增准入|承包商新增准入|三商黑名单)/.test(title)) return;
          add({
            title,
            url: '',
            list_text: text.slice(0, 1200),
          });
        });

        return {
          page_url: window.location.href,
          title: document.title || '',
          text: clean(document.body?.innerText || '').slice(0, 5000),
          candidates: output.slice(0, maxItems),
        };
      },
      { keywords: KEYWORDS, limit },
    );

    console.log(JSON.stringify({
      ok: true,
      url,
      fetched_at: new Date().toISOString(),
      ...snapshot,
    }));
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error?.stack || String(error));
  process.exit(1);
});
