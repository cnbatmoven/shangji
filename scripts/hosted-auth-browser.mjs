import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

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

function ensureDir(filePath) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
}

function writeJson(filePath, value) {
  ensureDir(filePath);
  fs.writeFileSync(filePath, JSON.stringify(value, null, 2), 'utf8');
}

function readJson(filePath) {
  return JSON.parse(fs.readFileSync(filePath, 'utf8'));
}

function help() {
  console.log(`Usage:
  node scripts/hosted-auth-browser.mjs start --login-url URL --profile-dir DIR --ready-file FILE --cdp-port PORT [--channel msedge]
  node scripts/hosted-auth-browser.mjs capture --cdp-port PORT --state-file FILE [--close]
  node scripts/hosted-auth-browser.mjs stop --cdp-port PORT
`);
}

async function start(args) {
  const loginUrl = String(args['login-url'] || '');
  const profileDir = String(args['profile-dir'] || '');
  const readyFile = String(args['ready-file'] || '');
  const cdpPort = Number(args['cdp-port'] || 0);
  const channel = args.channel ? String(args.channel) : undefined;
  const headless = String(args.headless || 'false') === 'true';

  if (!loginUrl || !profileDir || !readyFile || !cdpPort) {
    throw new Error('start requires --login-url, --profile-dir, --ready-file and --cdp-port');
  }

  fs.mkdirSync(profileDir, { recursive: true });
  const context = await chromium.launchPersistentContext(profileDir, {
    channel,
    headless,
    args: [`--remote-debugging-port=${cdpPort}`],
  });

  const page = context.pages()[0] || (await context.newPage());
  await page.goto(loginUrl, { waitUntil: 'domcontentloaded', timeout: 60000 });
  writeJson(readyFile, {
    ok: true,
    pid: process.pid,
    cdp_port: cdpPort,
    profile_dir: profileDir,
    login_url: loginUrl,
    started_at: new Date().toISOString(),
  });

  const close = async () => {
    try {
      await context.close();
    } finally {
      process.exit(0);
    }
  };
  context.on('close', () => process.exit(0));
  process.on('SIGINT', close);
  process.on('SIGTERM', close);
  await new Promise(() => {});
}

async function connect(cdpPort) {
  if (!cdpPort) {
    throw new Error('CDP port is required');
  }
  return chromium.connectOverCDP(`http://127.0.0.1:${cdpPort}`);
}

async function capture(args) {
  const cdpPort = Number(args['cdp-port'] || 0);
  const stateFile = String(args['state-file'] || '');
  if (!stateFile) {
    throw new Error('capture requires --state-file');
  }

  const browser = await connect(cdpPort);
  const context = browser.contexts()[0];
  if (!context) {
    throw new Error('No browser context found');
  }
  ensureDir(stateFile);
  const state = await context.storageState({ path: stateFile });
  const output = {
    ok: true,
    cdp_port: cdpPort,
    state_file: stateFile,
    cookie_count: Array.isArray(state.cookies) ? state.cookies.length : 0,
    origin_count: Array.isArray(state.origins) ? state.origins.length : 0,
    captured_at: new Date().toISOString(),
  };
  console.log(JSON.stringify(output));

  if (args.close) {
    await browser.close();
  } else {
    await browser.close();
  }
}

async function stop(args) {
  const cdpPort = Number(args['cdp-port'] || 0);
  const browser = await connect(cdpPort);
  await browser.close();
  console.log(JSON.stringify({ ok: true, stopped_at: new Date().toISOString() }));
}

async function main() {
  const args = parseArgs(process.argv);
  const command = args._[0] || '';
  if (!command || command === 'help' || args.help) {
    help();
    return;
  }
  if (command === 'start') {
    await start(args);
    return;
  }
  if (command === 'capture') {
    await capture(args);
    return;
  }
  if (command === 'stop') {
    await stop(args);
    return;
  }
  throw new Error(`Unknown command: ${command}`);
}

main().catch((error) => {
  console.error(error?.stack || String(error));
  process.exit(1);
});
