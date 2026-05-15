import { createRequire } from 'node:module';
import { spawnSync } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const scriptDir = dirname(fileURLToPath(import.meta.url));
const repoRoot = resolve(scriptDir, '..');

function parseArgs(argv) {
  const args = {};
  for (let index = 2; index < argv.length; index += 1) {
    const item = argv[index];
    if (!item.startsWith('--')) {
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

function cleanText(value, limit = 12000) {
  return String(value || '').replace(/\s+/g, ' ').trim().slice(0, limit);
}

function stripHtml(value) {
  return cleanText(
    String(value || '')
      .replace(/<script[\s\S]*?<\/script>/gi, ' ')
      .replace(/<style[\s\S]*?<\/style>/gi, ' ')
      .replace(/<[^>]+>/g, ' ')
      .replace(/&nbsp;/gi, ' ')
      .replace(/&amp;/gi, '&')
      .replace(/&lt;/gi, '<')
      .replace(/&gt;/gi, '>')
      .replace(/&quot;/gi, '"')
      .replace(/&#39;/g, "'"),
  );
}

function titleFromHtml(value) {
  const match = String(value || '').match(/<title[^>]*>([\s\S]*?)<\/title>/i);
  return cleanText(match ? stripHtml(match[1]) : '', 300);
}

function loadPlaywright() {
  const searchPaths = [resolve(repoRoot, 'frontend'), repoRoot, process.cwd()];
  const errors = [];
  for (const base of searchPaths) {
    try {
      const modulePath = require.resolve('playwright', { paths: [base] });
      return require(modulePath);
    } catch (error) {
      errors.push(`${base}: ${error?.message || String(error)}`);
    }
  }
  throw new Error(`Unable to load Playwright from project dependencies. ${errors.join(' | ')}`);
}

function chromiumCliArgs({ executablePath, url, timeout, check }) {
  const args = [
    '--headless=new',
    '--no-sandbox',
    '--disable-gpu',
    '--disable-dev-shm-usage',
    '--disable-background-networking',
    '--disable-extensions',
    '--disable-sync',
    '--hide-scrollbars',
    '--mute-audio',
  ];
  if (!check) {
    args.push(`--virtual-time-budget=${Math.min(timeout, 15000)}`);
  }
  args.push('--dump-dom', url);
  return { command: executablePath, args };
}

function renderWithChromiumCli({ executablePath, url, timeout, check = false }) {
  if (!executablePath) {
    throw new Error('Chromium executable path is required for CLI rendering');
  }
  const targetUrl = check ? 'data:text/html,<html><head><title>renderer-check</title></head><body>ok</body></html>' : url;
  const { command, args } = chromiumCliArgs({ executablePath, url: targetUrl, timeout, check });
  const result = spawnSync(command, args, {
    encoding: 'utf-8',
    errors: 'replace',
    maxBuffer: 8 * 1024 * 1024,
    timeout: Math.max(8000, timeout + 5000),
  });
  if (result.error) {
    throw result.error;
  }
  if (result.status !== 0) {
    throw new Error((result.stderr || result.stdout || `Chromium exited with ${result.status}`).trim().slice(0, 800));
  }
  const html = result.stdout || '';
  if (check) {
    return { ok: true, launched: true, engine: 'chromium-cli', executable_path: executablePath };
  }
  return {
    url,
    final_url: url,
    title: titleFromHtml(html),
    body_text: stripHtml(html),
    engine: 'chromium-cli',
  };
}

async function main() {
  const args = parseArgs(process.argv);
  const channel = args.channel ? String(args.channel) : undefined;
  const executablePath = args['executable-path'] ? String(args['executable-path']) : undefined;
  const engine = args.engine ? String(args.engine) : 'auto';
  const headless = String(args.headless || 'true') !== 'false';
  const launchOptions = { headless };
  if (executablePath) {
    launchOptions.executablePath = executablePath;
  } else if (channel) {
    launchOptions.channel = channel;
  }
  const timeout = Math.max(5000, Number(args.timeout || 20000));
  let playwright;
  if (engine !== 'chromium-cli') {
    try {
      playwright = loadPlaywright();
    } catch (error) {
      if (!executablePath) {
        throw error;
      }
    }
  }
  if (args.check) {
    if ((!playwright || engine === 'chromium-cli') && executablePath) {
      console.log(JSON.stringify(renderWithChromiumCli({ executablePath, url: '', timeout, check: true })));
      return;
    }
    const { chromium } = playwright;
    const browser = await chromium.launch(launchOptions);
    await browser.close();
    console.log(
      JSON.stringify({
        ok: true,
        launched: true,
        engine: 'playwright',
        channel: channel || 'bundled',
        executable_path: executablePath || '',
      }),
    );
    return;
  }
  const url = String(args.url || '');
  if (!url) {
    throw new Error('render-url requires --url');
  }

  if ((!playwright || engine === 'chromium-cli') && executablePath) {
    console.log(JSON.stringify(renderWithChromiumCli({ executablePath, url, timeout })));
    return;
  }

  const { chromium } = playwright;
  const browser = await chromium.launch(launchOptions);
  try {
    const page = await browser.newPage({
      userAgent:
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 ' +
        '(KHTML, like Gecko) Chrome/124.0 Safari/537.36',
      locale: 'zh-CN',
    });
    page.setDefaultTimeout(timeout);
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout });
    await page.waitForLoadState('networkidle', { timeout: Math.min(timeout, 8000) }).catch(() => {});
    await page.waitForTimeout(800);
    const title = cleanText(await page.title(), 300);
    const bodyText = cleanText(
      await page.locator('body').evaluate((node) => node.innerText || node.textContent || '').catch(() => ''),
    );
    console.log(
      JSON.stringify({
        url,
        final_url: page.url(),
        title,
        body_text: bodyText,
      }),
    );
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error?.stack || String(error));
  process.exit(1);
});
