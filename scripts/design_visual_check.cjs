'use strict';
// QA-only visual / accessibility contract for Miruku's "handbook refinement" design.
// Serves the real single-file page from disk, mocks only the HTTP/SSE transport, drives real
// Edge through puppeteer-core, and writes screenshots + design-visual-report.json to MIRUKU_QA_OUT.
// Product code is never modified. Run with NODE_PATH pointing at the puppeteer-core install.
const http = require('http');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
let puppeteer;
try {
  puppeteer = require('puppeteer-core');
} catch (primaryError) {
  // Keep the documented NODE_PATH invocation working, but also discover the
  // desktop profile's local install when the script is run directly.
  const localModules = process.env.DSH_DESKTOP_NODE_MODULES || path.join(
    process.env.USERPROFILE || process.env.HOME || '',
    '.dsh', 'profiles', 'desktop', 'node_modules'
  );
  try {
    puppeteer = require(path.join(localModules, 'puppeteer-core'));
  } catch (_fallbackError) {
    throw primaryError;
  }
}

const ROOT = path.resolve(__dirname, '..');
const TARGET = path.join(ROOT, 'miruku', 'api', 'static', 'index.html');
const OUT = path.resolve(process.env.MIRUKU_QA_OUT || path.join(ROOT, 'reports', 'redesign-20261229', 'after-qa'));
const EDGE = process.env.CHROME_PATH || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const SCRIPT_START = Date.now();
fs.mkdirSync(OUT, { recursive: true });
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

const SCORES = [
  '## 成绩账页',
  '',
  '下面只呈现录入的成绩，不重算 Rating，也不补造缺失列。',
  '',
  '| 曲目 | 难度 | 定数 | 达成率 | 单曲 Rating |',
  '| --- | --- | --- | --- | --- |',
  '| 系ぎて | MASTER | 14.9 | 100.8% | 325 |',
  '| Latent Kingdom | Re:MASTER | 15.0 | 100.2% | 318 |',
  '| QZKago Requiem | EXPERT | 14.4 | 99.6% | 289 |',
  '| ウミユリ海底譚 | ADVANCED | 12.4 | 98.4% | 210 |',
  '| ねぷた | BASIC | 7.0 | 97.2% | 120 |',
  '',
  '### 怎么读',
  '',
  '- SSS / SSS+ 才使用实底 IKB 评级章；其余评级只描边。',
  '- 难度签的颜色由难度列决定，不从曲名或正文猜。'
].join('\n');

const BOUNDARY_ROWS = [
  ['边界 C', 'BASIC', '7.0', '50.0%', '100'],
  ['边界 B', 'ADVANCED', '8.2', '60.0%', '120'],
  ['边界 BB', 'EXPERT', '10.1', '70.0%', '160'],
  ['边界 BBB', 'MASTER', '12.0', '75.0%', '180'],
  ['边界 A', 'Re:MASTER', '13.0', '80.0%', '205'],
  ['边界 AA', 'BASIC', '7.5', '90.0%', '230'],
  ['边界 AAA', 'ADVANCED', '9.0', '94.0%', '245'],
  ['边界 S', 'EXPERT', '11.0', '97.0%', '260'],
  ['边界 S+', 'MASTER', '13.7', '98.0%', '275'],
  ['边界 SS', 'Re:MASTER', '14.0', '99.0%', '285'],
  ['边界 SS+', 'BASIC', '8.0', '99.5%', '300'],
  ['边界 SSS', 'ADVANCED', '10.5', '100.0%', '320'],
  ['边界 SSS+', 'EXPERT', '13.9', '100.5%', '335'],
  ['边界 上限 101', 'MASTER', '15.0', '101.0%', '340'],
  ['边界 负例 49.9', 'Re:MASTER', '14.5', '49.9%', '0'],
  ['边界 负例 102.0', 'BASIC', '6.0', '102.0%', '0']
];
const BOUNDARY = [
  '## 评级边界',
  '',
  '| 曲目 | 难度 | 定数 | 达成率 | 单曲 Rating |',
  '| --- | --- | --- | --- | --- |',
  ...BOUNDARY_ROWS.map(r => '| ' + r.join(' | ') + ' |')
].join('\n');

const LONG_TITLE = '超長い楽曲名『終焉のリフレイン・アフターグロウ』ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ';
const LONG = [
  '## 长文本与多列压力样例',
  '',
  '### 已识别的五列成绩表',
  '',
  '| 曲目 | 难度 | 定数 | 达成率 | 单曲 Rating |',
  '| --- | --- | --- | --- | --- |',
  '| ' + LONG_TITLE + ' | Re:MASTER | 15.0 | 100.9% | 336 |',
  '| 短曲名对照 | MASTER | 14.2 | 99.8% | 301 |',
  '',
  '### 未识别的八列宽表（不得伪装成绩账行）',
  '',
  '| 曲名 | 谱面类型 | 版本 | 上线日期 | 别名 | 备注 | BPM | 时长 |',
  '| --- | --- | --- | --- | --- | --- | --- | --- |',
  '| ' + LONG_TITLE + ' | DX谱面 | 舞萌DX 2026 | 2026-12-24 | ' + LONG_TITLE + ' | ExtremelyLongUnbrokenMetadataToken_ABCDEFGHIJKLMNOPQRSTUVWXYZ_0123456789_ABCDEFGHIJKLMNOPQRSTUVWXYZ | 240 | 02:59 |',
  '| 普通曲目 | 标准谱面 | 舞萌DX 2025 | 2025-01-01 | 短别名 | 普通备注 | 180 | 02:10 |',
  '',
  '### 超长连续串段落',
  '',
  '为了确认正文、行内代码与链接在窄屏也不会把页面撑开：ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 与 `const supercalifragilisticexpialidociousIdentifier=0123456789;`。',
  '',
  '```js',
  'const veryLongIdentifierForOverflowCheck = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";',
  '```'
].join('\n');

const MIXED = [
  '## 结论与核对',
  '',
  '单曲 Rating 示例是 **296**。下面同时放一段解释、引用、链接、验算纸和真正的代码。',
  '',
  '> 先看短板，再决定练哪一首；引用块也要有足够的文字对比度。',
  '',
  '- 先核对定数',
  '- 再核对达成率',
  '',
  '[查看接口说明](https://example.com/docs)',
  '',
  '### 验算',
  '',
  '```calc',
  '13.7 × 1.003 × 21.6 = 296.80 → 296',
  '```',
  '',
  '### 实际代码',
  '',
  '```js',
  'const rating = 296;',
  'if (rating > 0) {',
  '  console.log(rating);',
  '}',
  '```',
  '',
  '结尾一行，确保复制按钮与完成时间都在视口内可访问。'
].join('\n');

let mode = 'normal';
let activeHolds = new Set();
function sse(res, event, data) {
  if (res.writableEnded || res.destroyed) return;
  res.write('event: ' + event + '\ndata: ' + JSON.stringify(data) + '\n\n');
}
function readBody(req) {
  return new Promise(resolve => {
    const chunks = [];
    req.on('data', c => chunks.push(c));
    req.on('end', () => resolve(Buffer.concat(chunks).toString('utf8')));
  });
}
function hold(res, ms) {
  return new Promise(resolve => {
    activeHolds.add(res);
    let done = false;
    const finish = () => {
      if (done) return;
      done = true; activeHolds.delete(res); clearTimeout(timer); resolve();
    };
    const timer = setTimeout(finish, ms);
    res.once('close', finish);
  });
}

const report = {
  startedAt: new Date().toISOString(),
  target: TARGET,
  out: OUT,
  browser: null,
  browserExecutable: EDGE,
  pageLogs: [],
  requests: [],
  tests: [],
  ids: []
};
function check(name, pass, detail) {
  const item = { name, pass: !!pass, detail };
  report.tests.push(item);
  const body = detail === undefined ? '' : ' — ' + (typeof detail === 'string' ? detail : JSON.stringify(detail));
  console.log((pass ? 'PASS ' : 'FAIL ') + name + body);
  return !!pass;
}

let browser;
let base = '';
const server = http.createServer(async (req, res) => {
  try {
    const url = new URL(req.url, 'http://127.0.0.1');
    const pathname = decodeURIComponent(url.pathname);
    if (req.method === 'GET' && (pathname === '/' || pathname === '/index.html')) {
      const bytes = fs.readFileSync(TARGET);
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Content-Length': bytes.length, 'Cache-Control': 'no-store' });
      res.end(bytes);
      return;
    }
    if (req.method === 'GET' && pathname === '/favicon.ico') {
      res.writeHead(204, { 'Cache-Control': 'no-store' });
      res.end();
      return;
    }
    if (req.method === 'GET' && pathname === '/health') {
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({ ok: true, model: 'deepseek-flash', llm_ready: true, llm_key_present: true, llm_last_error: null, mock: false, app_version: '1.0.0', songs: 1817, sheets: 7455 }));
      return;
    }
    if (req.method === 'GET' && pathname === '/version') {
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({ app_version: '1.0.0', region_version: 'QA fixture', data_version: 'qa-snapshot', data_release_date: '2026-12-04', data_snapshot: 'qa' }));
      return;
    }
    if (req.method === 'POST' && pathname === '/session/reset') {
      await readBody(req);
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ ok: true }));
      return;
    }
    if (req.method === 'POST' && pathname === '/chat/stream') {
      await readBody(req);
      const activeMode = mode;
      res.writeHead(200, { 'Content-Type': 'text/event-stream; charset=utf-8', 'Cache-Control': 'no-cache, no-transform', 'Connection': 'keep-alive', 'X-Accel-Buffering': 'no' });
      res.flushHeaders();
      if (activeMode === 'scores' || activeMode === 'boundary' || activeMode === 'long') {
        const text = activeMode === 'scores' ? SCORES : activeMode === 'boundary' ? BOUNDARY : LONG;
        sse(res, 'message', { text });
        await sleep(8);
        sse(res, 'done', { steps: 0 });
        res.end();
        return;
      }
      // normal / mixed / motion intentionally emit a real tool chain with one non-retryable-so-far failure.
      sse(res, 'tool_start', { name: 'search_songs' });
      await sleep(6);
      sse(res, 'tool_start', { name: 'bilibili_search' });
      await sleep(6);
      sse(res, 'tool_start', { name: 'calc_single_rating' });
      await sleep(6);
      sse(res, 'tool_end', { name: 'search_songs', ok: true });
      await sleep(6);
      sse(res, 'tool_end', { name: 'bilibili_search', ok: false, reason: 'B 站搜索暂时不可用：连接超时', retryable: true });
      await sleep(6);
      if (activeMode === 'motion') {
        await hold(res, 10000);
        if (!res.writableEnded && !res.destroyed) res.end();
        return;
      }
      sse(res, 'tool_end', { name: 'calc_single_rating', ok: true });
      await sleep(6);
      sse(res, 'message', { text: activeMode === 'mixed' ? MIXED : SCORES });
      await sleep(8);
      sse(res, 'done', { steps: 3 });
      res.end();
      return;
    }
    res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('not found');
  } catch (e) {
    if (!res.headersSent) res.writeHead(500, { 'Content-Type': 'text/plain' });
    if (!res.writableEnded) res.end('fixture error: ' + String(e && e.message || e));
  }
});

async function openPage(opts) {
  const { w, h, theme = 'light', reduced = false, label, beforeGoto = null } = opts;
  const context = browser.createBrowserContext ? await browser.createBrowserContext() : await browser.createIncognitoBrowserContext();
  const page = await context.newPage();
  await page.setViewport({ width: w, height: h, deviceScaleFactor: 1 });
  if (reduced) await page.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'reduce' }]);
  const log = { label, width: w, height: h, theme, reduced, consoleErrors: [], pageErrors: [], requestFailures: [], requests: [] };
  page.on('pageerror', e => log.pageErrors.push(String(e)));
  page.on('console', msg => { if (msg.type() === 'error') log.consoleErrors.push(msg.text()); });
  page.on('request', req => {
    const entry = { url: req.url(), type: req.resourceType() };
    log.requests.push(entry);
    report.requests.push({ label, ...entry });
  });
  page.on('requestfailed', req => {
    const f = req.failure();
    if (f && !/ERR_ABORTED/.test(f.errorText)) log.requestFailures.push(req.url() + ': ' + f.errorText);
  });
  await page.evaluateOnNewDocument(themeValue => {
    try {
      localStorage.setItem('miruku.theme', themeValue);
      localStorage.removeItem('miruku.mock');
      sessionStorage.removeItem('miruku.apiToken');
    } catch (_) {}
  }, theme);
  if (beforeGoto) await page.evaluateOnNewDocument(beforeGoto);
  await page.goto(base, { waitUntil: 'domcontentloaded' });
  await page.waitForFunction(() => {
    const input = document.querySelector('#input');
    return input && !input.disabled && document.querySelectorAll('#suggestions button').length === 5;
  }, { timeout: 8000 });
  await page.evaluate(() => document.fonts && document.fonts.ready);
  await page.waitForFunction(() => {
    const s = document.querySelector('#factService'), d = document.querySelector('#factData'), r = document.querySelector('#factRegion');
    return s && d && r && s.textContent !== '…' && d.textContent !== '…' && r.textContent !== '…';
  }, { timeout: 8000 });
  return { page, context, log };
}
async function closePage(handle, ignoreAborts = false) {
  report.pageLogs.push(handle.log);
  await handle.context.close().catch(() => {});
}
async function shot(page, name) {
  await sleep(260);
  const file = path.join(OUT, name);
  await page.screenshot({ path: file });
  const stat = fs.statSync(file);
  report.ids.push(name);
  return { name, bytes: stat.size };
}
async function send(page, text) {
  await page.evaluate(value => {
    const input = document.querySelector('#input');
    input.value = value;
    input.dispatchEvent(new Event('input', { bubbles: true }));
  }, text);
  await page.click('#send');
}
async function waitFinished(page, timeout = 8000) {
  await page.waitForFunction(() => {
    const rows = document.querySelectorAll('#messages .msg.bot');
    if (!rows.length) return false;
    const last = rows[rows.length - 1];
    return !!(last.querySelector('.finishHint') || last.querySelector('.errTitle'));
  }, { timeout });
  await sleep(260);
}
async function scrollTo(page, selector, offset = 6) {
  return page.evaluate(({ selector, offset }) => {
    const log = document.querySelector('#log');
    const el = document.querySelector(selector);
    if (!log || !el) return false;
    const lr = log.getBoundingClientRect();
    const er = el.getBoundingClientRect();
    log.scrollTop += er.top - lr.top - offset;
    return true;
  }, { selector, offset });
}

function homeMetrics(page) {
  return page.evaluate(() => {
    const visible = el => {
      if (!el) return false;
      const cs = getComputedStyle(el);
      const r = el.getBoundingClientRect();
      return cs.display !== 'none' && cs.visibility !== 'hidden' && parseFloat(cs.opacity) > 0.01 && r.width > 0 && r.height > 0;
    };
    const rect = el => { const r = el.getBoundingClientRect(); return { left: +r.left.toFixed(2), top: +r.top.toFixed(2), right: +r.right.toFixed(2), bottom: +r.bottom.toFixed(2), width: +r.width.toFixed(2), height: +r.height.toFixed(2) }; };
    const root = getComputedStyle(document.documentElement);
    const body = getComputedStyle(document.body);
    const main = document.querySelector('main');
    const log = document.querySelector('#log');
    const composer = document.querySelector('.composer');
    const welcome = document.querySelector('#welcome');
    const inputWrap = document.querySelector('.inputWrap');
    const topbar = document.querySelector('header.topbar');
    const brandTitle = document.querySelector('.brand h1');
    const actions = document.querySelector('.actions');
    const buttons = [...document.querySelectorAll('.actions button')];
    const descs = [...document.querySelectorAll('#suggestions .desc')];
    const sug = document.querySelector('#suggestions'), sugButton = sug.querySelector('button'), sugAfter = getComputedStyle(sugButton, '::after'), sugBefore = getComputedStyle(sug.querySelector('button + button') || sugButton, '::before'), sugCS = getComputedStyle(sug), sugBtnCS = getComputedStyle(sugButton), hint = null;
    const visibleLeafNumbers = [...welcome.querySelectorAll('*')].filter(el => el.children.length === 0 && visible(el) && /^0[1-5]$/.test((el.textContent || '').trim()));
    const eyebrowLike = [...welcome.querySelectorAll('*')].filter(el => visible(el) && /(eyebrow|kicker|overline|composerTag|deskHead|sugMeta|sugNum|sugIndex)/i.test(el.className || ''));
    const visibleArrows = [...document.querySelectorAll('#suggestions .sugArrow')].filter(visible);
    return {
      theme: document.documentElement.getAttribute('data-theme'),
      viewport: { w: innerWidth, h: innerHeight },
      doc: { sw: document.documentElement.scrollWidth, sh: document.documentElement.scrollHeight, bodySW: document.body.scrollWidth },
      rects: {
        main: rect(main), log: rect(log), composer: rect(composer), inputWrap: rect(inputWrap), welcome: rect(welcome),
        topbar: topbar ? rect(topbar) : null, brand: rect(document.querySelector('.brand')), brandTitle: rect(brandTitle),
        actions: actions ? rect(actions) : null, actionButtons: buttons.map(rect), send: rect(document.querySelector('#send'))
      },
      tokens: {
        desk: root.getPropertyValue('--desk').trim(), paper: root.getPropertyValue('--paper').trim(), text: root.getPropertyValue('--text').trim(), text2: root.getPropertyValue('--text-2').trim(), text3: root.getPropertyValue('--text-3').trim(),
        accent: root.getPropertyValue('--accent').trim(), button: root.getPropertyValue('--button').trim(), surface: root.getPropertyValue('--surface').trim(),
        radiusPage: root.getPropertyValue('--radius-page').trim(), radiusDock: root.getPropertyValue('--radius-dock').trim(), radiusCard: root.getPropertyValue('--radius-card').trim(),
        radiusControl: root.getPropertyValue('--radius-control').trim(), radiusField: root.getPropertyValue('--radius-field').trim(),
        fontNumeric: root.getPropertyValue('--font-numeric').trim(), fontSerif: root.getPropertyValue('--font-serif').trim(), fontSans: root.getPropertyValue('--font-sans').trim()
      },
      computed: {
        bodyBg: body.backgroundColor, mainBg: getComputedStyle(main).backgroundColor, mainRadius: getComputedStyle(main).borderRadius,
        heroFont: getComputedStyle(document.querySelector('.heroLead')).fontFamily, heroSize: getComputedStyle(document.querySelector('.heroLead')).fontSize,
        bubbleFont: null, brandFont: getComputedStyle(brandTitle).fontFamily, brandSize: getComputedStyle(brandTitle).fontSize
      },
      hero: { lead: document.querySelector('.heroLead')?.innerText.trim(), sub: document.querySelector('.heroSub')?.innerText.trim(), title: document.querySelector('.sugTitle')?.innerText.trim() },
      suggestions: [...document.querySelectorAll('#suggestions button')].map((b, i) => {
        const d = b.querySelector('.desc'); const br = b.getBoundingClientRect(); const dr = d.getBoundingClientRect();
        return { i, q: b.dataset.q || '', label: b.querySelector('.label')?.innerText.trim() || '', desc: d?.innerText.trim() || '', visible: visible(b), rect: rect(b), descRect: rect(d), descInside: dr.left >= br.left - 0.5 && dr.right <= br.right + 0.5 && dr.top >= br.top - 0.5 && dr.bottom <= br.bottom + 0.5, descClipped: d.scrollWidth > d.clientWidth + 1 || d.scrollHeight > d.clientHeight + 1 };
      }),
      suggestionPanel: {
        radius: sugCS.borderRadius, gap: sugCS.gap, bg: sugCS.backgroundColor, borderTopWidth: sugCS.borderTopWidth, overflow: sugCS.overflow,
        buttonRadius: sugBtnCS.borderRadius, buttonShadow: sugBtnCS.boxShadow, dividerHeight: sugBefore.height, dividerBg: sugBefore.backgroundColor,
        afterContent: sugAfter.content, afterDisplay: sugAfter.display, afterColor: sugAfter.color, afterOpacity: sugAfter.opacity,
        marginTop: sugCS.marginTop, hintText: hint ? hint.innerText.trim() : '', hintDisplay: hint ? getComputedStyle(hint).display : 'missing'
      },
      removedStatus: {
        dock: document.querySelectorAll('#statusDock').length,
        toggle: document.querySelectorAll('#statusToggle').length,
        chips: document.querySelectorAll('[id^="chip"]').length,
        suggestionHead: document.querySelectorAll('.suggestionHead,.sugTitle,.sugHint').length
      },
      statusFacts: {
        labels: [...document.querySelectorAll('#statusFacts dt')].map(e => e.textContent.trim()),
        rows: [...document.querySelectorAll('#statusFacts .fact')].map(f => {
          const dd = f.querySelector('dd'), cs = getComputedStyle(f), ds = getComputedStyle(dd), r = f.getBoundingClientRect();
          return {
            label: f.querySelector('dt').textContent.trim(), value: dd.textContent.trim(), tone: dd.dataset.state || '',
            bg: cs.backgroundColor, border: cs.borderTopWidth, shadow: cs.boxShadow, radius: cs.borderRadius,
            decoration: f.querySelectorAll('.dot,svg,img,canvas').length, clipped: dd.scrollWidth > dd.clientWidth + 1 || r.right > innerWidth + 0.75,
            left: +r.left.toFixed(2), right: +r.right.toFixed(2), top: +r.top.toFixed(2), bottom: +r.bottom.toFixed(2),
          };
        })
      },
      welcomeText: welcome.innerText.replace(/\s+/g, ' ').trim(),
      decorative: {
        composerTagCount: document.querySelectorAll('.composerTag').length,
        composerTagVisible: [...document.querySelectorAll('.composerTag')].filter(visible).length,
        deskHeadCount: document.querySelectorAll('.deskHead').length,
        deskHeadVisible: [...document.querySelectorAll('.deskHead')].filter(visible).length,
        bodyBefore: getComputedStyle(document.body, '::before').content,
        bodyAfter: getComputedStyle(document.body, '::after').content,
        welcomeVisibleNumbers: visibleLeafNumbers.map(e => e.textContent.trim()),
        eyebrowLike: eyebrowLike.map(e => e.className),
        visibleArrows: visibleArrows.length,
        decorativeSvgInWelcome: welcome.querySelectorAll('svg').length,
        welcomeNumberishText: (welcome.innerText.match(/(^|\n)\s*0[1-5]\s*(\n|$)/g) || []).length
      },
      brand: {
        text: brandTitle.innerText.trim(), childNodes: [...document.querySelector('.brand').childNodes].filter(n => n.nodeType === 1).map(n => n.tagName),
        graphics: document.querySelectorAll('.brand svg,.brand img,.brand canvas').length
      }
    };
  });
}

function auditAllText(page) {
  return page.evaluate(() => {
    const parse = s => {
      if (!s || s === 'transparent') return [0, 0, 0, 0];
      const m = s.match(/rgba?\(([^)]+)\)/);
      if (!m) return null;
      const p = m[1].split(/[ ,/]+/).map(parseFloat);
      return [p[0], p[1], p[2], p[3] === undefined ? 1 : p[3]];
    };
    const blend = (fg, bg) => [fg[0] * fg[3] + bg[0] * (1 - fg[3]), fg[1] * fg[3] + bg[1] * (1 - fg[3]), fg[2] * fg[3] + bg[2] * (1 - fg[3]), 1];
    const lum = c => {
      const f = v => { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
      return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]);
    };
    const cr = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
    const rgbStr = c => 'rgb(' + c.slice(0, 3).map(v => Math.round(v)).join(', ') + ')';
    const bgOf = el => {
      const chain = []; for (let e = el; e; e = e.parentElement) chain.push(e); chain.reverse();
      let out = [255, 255, 255, 1]; let image = false;
      for (const e of chain) {
        const cs = getComputedStyle(e);
        if (cs.backgroundImage && cs.backgroundImage !== 'none') image = true;
        const p = parse(cs.backgroundColor);
        if (p && p[3] > 0) out = blend(p, out);
      }
      return { rgb: out, image };
    };
    const visible = el => {
      if (el.closest('[hidden],.sr-only,.skip,option')) return false;
      const cs = getComputedStyle(el); const r = el.getBoundingClientRect();
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) <= 0.01) return false;
      if (r.width <= 0 || r.height <= 0) return false;
      if (r.right < -1 || r.left > innerWidth + 1) return false; // deliberately skip the off-canvas skip link
      return true;
    };
    const rows = [];
    for (const el of document.querySelectorAll('body *')) {
      if (['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'OPTION'].includes(el.tagName)) continue;
      if (!visible(el)) continue;
      const direct = [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('').replace(/\s+/g, ' ').trim();
      if (!direct) continue;
      const cs = getComputedStyle(el);
      const fg = parse(cs.color); if (!fg) continue;
      const bg = bgOf(el); const fgC = blend(fg, bg.rgb); const ratio = cr(fgC, bg.rgb);
      const fs = parseFloat(cs.fontSize), fw = parseInt(cs.fontWeight, 10) || 400;
      const large = fs >= 24 || (fs >= 18.66 && fw >= 700);
      const disabled = !!(el.disabled || el.closest('[disabled]'));
      rows.push({ tag: el.tagName, id: el.id || '', cls: String(el.className && el.className.baseVal !== undefined ? el.className.baseVal : el.className || '').slice(0, 70), text: direct.slice(0, 46), contrast: +ratio.toFixed(2), threshold: large ? 3 : 4.5, fontSize: fs, fontWeight: fw, fg: cs.color, bg: rgbStr(bg.rgb), bgImage: bg.image, disabled });
    }
    for (const el of document.querySelectorAll('textarea,input[placeholder]')) {
      if (!visible(el)) continue;
      const ph = el.getAttribute('placeholder') || ''; if (!ph) continue;
      const cs = getComputedStyle(el, '::placeholder'); const fg = parse(cs.color); if (!fg) continue;
      const bg = bgOf(el); const ratio = cr(blend(fg, bg.rgb), bg.rgb);
      rows.push({ tag: el.tagName, id: el.id || '', cls: '::placeholder', text: ph.slice(0, 46), contrast: +ratio.toFixed(2), threshold: 4.5, fontSize: parseFloat(cs.fontSize), fontWeight: parseInt(cs.fontWeight, 10) || 400, fg: cs.color, bg: rgbStr(bg.rgb), bgImage: bg.image, disabled: false });
    }
    return rows;
  });
}
function contrastSummary(rows) {
  const failures = rows.filter(r => !r.disabled && r.contrast + 0.005 < r.threshold);
  const enabled = rows.filter(r => !r.disabled);
  const min = enabled.slice().sort((a, b) => a.contrast - b.contrast)[0] || null;
  return { count: rows.length, enabled: enabled.length, disabled: rows.length - enabled.length, failures, min, below45: rows.filter(r => r.contrast < 4.5).length };
}

function tableDesktopMetrics(page) {
  return page.evaluate(() => {
    const rect = el => { const r = el.getBoundingClientRect(); return { left: +r.left.toFixed(2), top: +r.top.toFixed(2), right: +r.right.toFixed(2), bottom: +r.bottom.toFixed(2), width: +r.width.toFixed(2), height: +r.height.toFixed(2) }; };
    const log = document.querySelector('#log'), table = document.querySelector('.bubble table.md'), msg = table.closest('.msg');
    const rows = [...table.querySelectorAll('tbody tr')].map(tr => ({
      rect: rect(tr), display: getComputedStyle(tr).display, cursor: getComputedStyle(tr).cursor,
      cells: [...tr.querySelectorAll('td')].map(td => {
        const cv = td.querySelector('.cellValue'); const cs = getComputedStyle(td); const cvs = cv ? getComputedStyle(cv) : null;
        return { col: td.dataset.col || '', role: td.dataset.role || '', classes: td.className, text: cv ? cv.innerText.trim() : td.innerText.trim(), rect: rect(td), valueRect: cv ? rect(cv) : null, align: cs.textAlign, fontFamily: cs.fontFamily, fontSize: parseFloat(cs.fontSize), fontWeight: parseInt(cs.fontWeight, 10) || 400, color: cs.color, bg: cs.backgroundColor, valueFontFamily: cvs ? cvs.fontFamily : '', valueFontSize: cvs ? parseFloat(cvs.fontSize) : 0, valueFontWeight: cvs ? (parseInt(cvs.fontWeight, 10) || 400) : 0, valueColor: cvs ? cvs.color : '', overflow: td.scrollWidth > td.clientWidth + 1 };
      }),
      stamp: tr.querySelector('.rankStamp') ? (() => { const s = tr.querySelector('.rankStamp'); const cs = getComputedStyle(s); return { text: s.textContent.trim(), title: s.title, isTop: s.classList.contains('is-top'), rect: rect(s), fontSize: parseFloat(cs.fontSize), fontWeight: parseInt(cs.fontWeight, 10) || 400, color: cs.color, bg: cs.backgroundColor, borderColor: cs.borderColor, transform: cs.transform }; })() : null
    }));
    const ths = [...table.querySelectorAll('thead th')].map(th => ({ text: th.innerText.trim(), col: th.dataset.col || '', align: getComputedStyle(th).textAlign, rect: rect(th) }));
    const cellOverflow = rows.flatMap(r => r.cells.filter(c => c.rect.left < r.rect.left - 0.75 || c.rect.right > r.rect.right + 0.75 || c.rect.top < r.rect.top - 0.75 || c.rect.bottom > r.rect.bottom + 0.75).map(c => c.text));
    const before = table.closest('.msg').querySelector('.body');
    return {
      viewport: { w: innerWidth, h: innerHeight }, docSW: document.documentElement.scrollWidth, bodySW: document.body.scrollWidth,
      log: rect(log), table: rect(table), msg: rect(msg), ledger: table.dataset.ledger || '', display: getComputedStyle(table).display, tableLayout: getComputedStyle(table).tableLayout,
      tableScrollWidth: table.scrollWidth, tableClientWidth: table.clientWidth, logClientWidth: log.clientWidth, logClientHeight: log.clientHeight, logScrollHeight: log.scrollHeight,
      tableBg: getComputedStyle(table).backgroundColor, tableRadius: getComputedStyle(table).borderRadius, tableFont: getComputedStyle(table).fontFamily,
      bodyBefore: getComputedStyle(before, '::before').content, bodyBeforeDisplay: getComputedStyle(before, '::before').display,
      ths, rows, cellOverflow, overflow: document.documentElement.scrollWidth > innerWidth + 1 || table.scrollWidth > log.clientWidth + 1 || table.getBoundingClientRect().right > log.getBoundingClientRect().right + 0.75,
      tableInLog: table.getBoundingClientRect().top >= log.getBoundingClientRect().top - 0.75 && table.getBoundingClientRect().bottom <= log.getBoundingClientRect().bottom + 0.75
    };
  });
}

function tableContrast(page) {
  return page.evaluate(() => {
    const parse = s => { if (!s || s === 'transparent') return [0, 0, 0, 0]; const m = s.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).map(parseFloat); return [p[0], p[1], p[2], p[3] === undefined ? 1 : p[3]]; };
    const blend = (fg, bg) => [fg[0] * fg[3] + bg[0] * (1 - fg[3]), fg[1] * fg[3] + bg[1] * (1 - fg[3]), fg[2] * fg[3] + bg[2] * (1 - fg[3]), 1];
    const lum = c => { const f = v => { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
    const cr = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
    const bgOf = el => { const chain = []; for (let e = el; e; e = e.parentElement) chain.push(e); chain.reverse(); let out = [255, 255, 255, 1]; for (const e of chain) { const p = parse(getComputedStyle(e).backgroundColor); if (p && p[3] > 0) out = blend(p, out); } return out; };
    const rgbStr = c => 'rgb(' + c.slice(0, 3).map(v => Math.round(v)).join(', ') + ')';
    const item = el => { const cs = getComputedStyle(el); const fg = parse(cs.color); const bg = bgOf(el); return { text: el.innerText.trim(), fg: cs.color, bg: rgbStr(bg), contrast: +cr(blend(fg, bg), bg).toFixed(2), fontSize: parseFloat(cs.fontSize), fontWeight: parseInt(cs.fontWeight, 10) || 400 }; };
    const tags = [...document.querySelectorAll('.bubble td.has-diff .cellValue')].map(el => ({ cls: [...el.closest('td').classList].find(c => c.startsWith('diff-')), ...item(el) }));
    const stamps = [...document.querySelectorAll('.bubble .rankStamp')].map(el => ({ isTop: el.classList.contains('is-top'), title: el.title, transform: getComputedStyle(el).transform, ...item(el) }));
    const unique = (arr, key) => { const map = new Map(); for (const x of arr) { if (!map.has(x[key])) map.set(x[key], x); } return [...map.values()]; };
    return { tags, stamps, uniqueTags: unique(tags, 'cls'), uniqueStamps: unique(stamps, 'text') };
  });
}

function tableMobileMetrics(page) {
  return page.evaluate(() => {
    const rect = el => { const r = el.getBoundingClientRect(); return { left: +r.left.toFixed(2), top: +r.top.toFixed(2), right: +r.right.toFixed(2), bottom: +r.bottom.toFixed(2), width: +r.width.toFixed(2), height: +r.height.toFixed(2) }; };
    const inside = (a, b, tol = 0.75) => a.left >= b.left - tol && a.right <= b.right + tol && a.top >= b.top - tol && a.bottom <= b.bottom + tol;
    const log = document.querySelector('#log'), table = document.querySelector('.bubble table.md'), composer = document.querySelector('.composer');
    const lr = log.getBoundingClientRect(), cr = composer.getBoundingClientRect(), vr = { left: 0, top: 0, right: innerWidth, bottom: Math.min(innerHeight, cr.top) };
    const rows = [...table.querySelectorAll('tbody tr')].map((tr, index) => {
      const trr = tr.getBoundingClientRect();
      const cells = [...tr.querySelectorAll('td')].map(td => {
        const cv = td.querySelector('.cellValue'), cl = td.querySelector('.cellLabel');
        const cs = getComputedStyle(td), cvs = cv ? getComputedStyle(cv) : null;
        const cvr = cv ? rect(cv) : null, tdr = rect(td);
        return { col: td.dataset.col || '', role: td.dataset.role || '', classes: td.className, text: cv ? cv.innerText.trim() : td.innerText.trim(), label: cl ? cl.innerText.trim() : '', labelDisplay: cl ? getComputedStyle(cl).display : 'none', rect: tdr, valueRect: cvr, display: cs.display, fontFamily: cs.fontFamily, fontSize: parseFloat(cs.fontSize), fontWeight: parseInt(cs.fontWeight, 10) || 400, valueFontFamily: cvs ? cvs.fontFamily : '', valueFontSize: cvs ? parseFloat(cvs.fontSize) : 0, valueFontWeight: cvs ? (parseInt(cvs.fontWeight, 10) || 400) : 0, valueColor: cvs ? cvs.color : '', valueOverflow: cv ? (cv.scrollWidth > cv.clientWidth + 1) : false, valueInsideTd: cvr ? inside(cvr, tdr, 2.5) : false, tdInsideRow: inside(tdr, rect(tr), 1.5) };
      });
      const stampEl = tr.querySelector('.rankStamp');
      const stamp = stampEl ? (() => { const s = rect(stampEl), cs = getComputedStyle(stampEl); return { text: stampEl.textContent.trim(), title: stampEl.title, isTop: stampEl.classList.contains('is-top'), rect: s, fontSize: parseFloat(cs.fontSize), fontWeight: parseInt(cs.fontWeight, 10) || 400, color: cs.color, bg: cs.backgroundColor, borderColor: cs.borderColor, insideRow: inside(s, rect(tr), 2.5), insideViewport: inside(s, vr, 0.5), inRateCell: inside(s, cells.find(c => c.col === 'rate').rect, 2.5) }; })() : null;
      const inLog = inside({ left: trr.left, right: trr.right, top: trr.top, bottom: trr.bottom }, { left: vr.left, right: vr.right, top: lr.top, bottom: Math.min(lr.bottom, vr.bottom) }, 0.75);
      const required = ['song', 'diff', 'req', 'rate', 'score'].every(col => cells.some(c => c.col === col && c.text.length > 0));
      const stampInViewport = !!stamp && stamp.insideViewport;
      const layoutOk = cells.every(c => c.tdInsideRow && c.valueInsideTd && !c.valueOverflow) && !!stamp && stamp.insideRow && stamp.inRateCell;
      return { index, rect: rect(tr), display: getComputedStyle(tr).display, cursor: getComputedStyle(tr).cursor, borderTopColor: getComputedStyle(tr).borderTopColor, boxShadow: getComputedStyle(tr).boxShadow, gridTemplateColumns: getComputedStyle(tr).gridTemplateColumns, gridTemplateAreas: getComputedStyle(tr).gridTemplateAreas, cells, stamp, inLog, required, layoutOk, stampInViewport, fullyVisible: inLog && layoutOk && required && stampInViewport };
    });
    const before = table.closest('.msg').querySelector('.body');
    return {
      viewport: { w: innerWidth, h: innerHeight, composerTop: +cr.top.toFixed(2) }, docSW: document.documentElement.scrollWidth, bodySW: document.body.scrollWidth,
      log: rect(log), table: rect(table), composer: rect(composer), ledger: table.dataset.ledger || '', tableDisplay: getComputedStyle(table).display, tableScrollWidth: table.scrollWidth, tableClientWidth: table.clientWidth,
      logScrollTop: log.scrollTop, logScrollHeight: log.scrollHeight, logClientHeight: log.clientHeight,
      bodyBefore: getComputedStyle(before, '::before').content,
      rows, fullRows: rows.filter(r => r.fullyVisible), overflow: document.documentElement.scrollWidth > innerWidth + 1 || table.scrollWidth > log.clientWidth + 1 || table.getBoundingClientRect().right > lr.right + 0.75
    };
  });
}

function layoutGeneral(page) {
  return page.evaluate(() => {
    const rect = el => { const r = el.getBoundingClientRect(); return { left: +r.left.toFixed(2), top: +r.top.toFixed(2), right: +r.right.toFixed(2), bottom: +r.bottom.toFixed(2), width: +r.width.toFixed(2), height: +r.height.toFixed(2) }; };
    const sel = s => document.querySelector(s);
    const info = el => el ? { text: el.innerText.replace(/\s+/g, ' ').trim().slice(0, 90), rect: rect(el), scrollWidth: el.scrollWidth, clientWidth: el.clientWidth, clipped: el.scrollWidth > el.clientWidth + 1, display: getComputedStyle(el).display } : null;
    const facts = [...document.querySelectorAll('#statusFacts .fact')].map(f => {
      const dd = f.querySelector('dd'), cs = getComputedStyle(f), r = rect(f);
      return { label: f.querySelector('dt').textContent.trim(), value: dd.textContent.trim(), tone: dd.dataset.state || '', bg: cs.backgroundColor, border: cs.borderTopWidth, shadow: cs.boxShadow, decoration: f.querySelectorAll('.dot,svg,img,canvas').length, rect: r, clipped: dd.scrollWidth > dd.clientWidth + 1 };
    });
    const top = sel('header.topbar'), main = sel('main'), brand = sel('.brand h1'), actions = sel('.actions');
    const root = getComputedStyle(document.documentElement), body = getComputedStyle(document.body), mcs = getComputedStyle(main);
    return {
      viewport: { w: innerWidth, h: innerHeight }, docSW: document.documentElement.scrollWidth, bodySW: document.body.scrollWidth, overflow: document.documentElement.scrollWidth > innerWidth + 1,
      topbar: top ? rect(top) : null, main: rect(main), mainRadius: mcs.borderRadius, mainBg: mcs.backgroundColor, bodyBg: body.backgroundColor,
      brand: brand ? rect(brand) : null, actions: actions ? rect(actions) : null, actionButtons: actions ? [...actions.querySelectorAll('button')].map(rect) : [],
      facts, oldStatusNodes: document.querySelectorAll('#statusDock,#statusToggle,[id^="chip"],.railLabel').length, log: info(sel('#log')), composer: info(sel('.composer')), inputWrap: info(sel('.inputWrap')), table: info(sel('.bubble table.md')),
      tokenPaper: root.getPropertyValue('--paper').trim(), tokenDesk: root.getPropertyValue('--desk').trim()
    };
  });
}

function auditTouch(page) {
  return page.evaluate(() => {
    const rect = el => { const r = el.getBoundingClientRect(); return { left: +r.left.toFixed(2), top: +r.top.toFixed(2), right: +r.right.toFixed(2), bottom: +r.bottom.toFixed(2), width: +r.width.toFixed(2), height: +r.height.toFixed(2) }; };
    const rows = [];
    const selector = 'button, select, #mockToggle, a[href]';
    for (const el of document.querySelectorAll(selector)) {
      if (el.closest('[hidden],.sr-only,.skip,option')) continue;
      if (el.matches('a[href]') && el.closest('.bubble')) continue; // inline prose links are text, not primary controls
      if (el.disabled) continue;
      const cs = getComputedStyle(el); const r = el.getBoundingClientRect();
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) <= 0.01 || r.width <= 0 || r.height <= 0) continue;
      if (r.bottom < -1 || r.top > innerHeight + 1) continue; // offscreen sheet controls are audited when their sheet is open
      const target = el.id === 'mockToggle' ? el.closest('label') : el;
      const tr = target.getBoundingClientRect();
      rows.push({ tag: el.tagName, id: el.id || '', cls: String(el.className || '').slice(0, 50), text: (el.innerText || el.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().slice(0, 28), rect: rect(target), pass: tr.width + 0.25 >= 44 && tr.height + 0.25 >= 44 });
    }
    return rows;
  });
}

async function testDesktopHome(theme) {
  const h = await openPage({ w: 1440, h: 900, theme, label: 'desktop-home-' + theme });
  const p = h.page;
  const suffix = '桌面 1440×900 首页 ' + (theme === 'light' ? '亮' : '暗');
  const beforeStreams = report.requests.filter(r => r.url.includes('/chat/stream')).length;
  const home = await homeMetrics(p);
  const s = await shot(p, 'design-desktop-1440-home-' + theme + '.png');
  const fills = [];
  for (let i = 0; i < home.suggestions.length; i++) {
    await p.click('#suggestions button:nth-child(' + (i + 1) + ')');
    await sleep(45);
    fills.push(await p.evaluate(() => ({ value: document.querySelector('#input').value, msgs: document.querySelectorAll('#messages .msg').length, welcomeVisible: !!document.querySelector('#welcome') && getComputedStyle(document.querySelector('#welcome')).display !== 'none', sendDisabled: document.querySelector('#send').disabled })));
  }
  const afterStreams = report.requests.filter(r => r.url.includes('/chat/stream')).length;
  const touch = await auditTouch(p);
  const contrastRows = await auditAllText(p);
  const cs = contrastSummary(contrastRows);
  const light = theme === 'light';
  check(suffix + ' · 无横向溢出且纸页几何成立（1128×876）', home.doc.sw <= 1440 && home.rects.main.width >= 1120 && home.rects.main.width <= 1132 && home.rects.main.height >= 868 && home.rects.main.height <= 880 && home.rects.main.right <= 1440.5 && home.rects.main.bottom <= 900.5, { main: home.rects.main, doc: home.doc });
  check(suffix + ' · 新色板/圆角/字体 token 为真实计算值', home.tokens.paper === (light ? '#f2f1ec' : '#071529') && home.tokens.text === (light ? '#0a1f3d' : '#f1eee3') && home.tokens.accent === (light ? '#002fa7' : '#8daeff') && home.tokens.desk === (light ? '#0a1f3d' : '#030c19') && home.tokens.radiusPage === '26px' && home.tokens.radiusCard === '16px' && home.tokens.radiusControl === '14px' && /Bahnschrift/.test(home.tokens.fontNumeric), { tokens: home.tokens, mainBg: home.computed.mainBg, mainRadius: home.computed.mainRadius });
  check(suffix + ' · 纸页落在深蓝桌垫上', home.computed.mainBg === (light ? 'rgb(242, 241, 236)' : 'rgb(7, 21, 41)') && home.computed.bodyBg === (light ? 'rgb(10, 31, 61)' : 'rgb(3, 12, 25)') && home.computed.mainRadius === '26px', { mainBg: home.computed.mainBg, bodyBg: home.computed.bodyBg, mainRadius: home.computed.mainRadius });
  check(suffix + ' · 五条例句标签与说明完整可见', home.suggestions.length === 5 && home.suggestions.every(x => x.visible && x.label && x.desc && x.q && x.descInside && !x.descClipped), home.suggestions.map(x => ({ label: x.label, desc: x.desc, clipped: x.descClipped, descInside: x.descInside })));
  const sp = home.suggestionPanel;
  check(suffix + ' · 五条例句合为一张目录纸卡（发丝分隔 / 无堆叠胶囊阴影 / 右侧「填入」）', sp.radius === '18px' && sp.gap === '0px' && sp.borderTopWidth === '1px' && sp.bg === (light ? 'rgb(251, 250, 245)' : 'rgb(16, 35, 63)') && sp.overflow === 'hidden' && sp.buttonRadius === '0px' && sp.buttonShadow === 'none' && sp.dividerHeight === '1px' && sp.afterContent.includes('填入') && sp.afterDisplay !== 'none' && parseFloat(sp.afterOpacity) >= 0.65, sp);
  const expectedFacts = [['服务', '在线', 'ok'], ['模型', 'deepseek-flash', ''], ['数据', '1817 曲 / 7455 谱', ''], ['版本', 'v1.0.0', ''], ['地区', '国服', '']];
  const factsOk = home.statusFacts.labels.join('|') === '服务|模型|数据|版本|地区' && home.statusFacts.rows.length === 5 && expectedFacts.every(([label, value, tone], i) => {
    const f = home.statusFacts.rows[i];
    return f.label === label && f.value === value && f.tone === tone && f.bg === 'rgba(0, 0, 0, 0)' && f.border === '0px' && f.shadow === 'none' && f.radius === '0px' && f.decoration === 0 && !f.clipped;
  });
  check(suffix + ' · 五项关键事实以无卡片/无装饰信息恢复，旧状态卡与多余小字仍清零，按钮与输入坞对齐', factsOk && home.removedStatus.dock === 0 && home.removedStatus.toggle === 0 && home.removedStatus.chips === 0 && home.removedStatus.suggestionHead === 0 && sp.hintDisplay === 'missing' && sp.marginTop === '16px' && home.rects.actionButtons.length === 3 && Math.abs(home.rects.actionButtons[0].top - home.rects.inputWrap.top) < 0.75 && Math.abs(home.rects.actionButtons[2].bottom - home.rects.actions.bottom) < 0.75 && Math.abs(home.rects.actionButtons[2].bottom - home.rects.inputWrap.bottom) < 0.75, { facts: home.statusFacts.rows, removed: home.removedStatus, suggestionPanel: { marginTop: sp.marginTop, hintDisplay: sp.hintDisplay }, newButton: home.rects.actionButtons[0], lastButton: home.rects.actionButtons[2], actions: home.rects.actions, inputWrap: home.rects.inputWrap });
  check(suffix + ' · 五条例句逐一点击只填入草稿/不发送', fills.length === 5 && fills.every((f, i) => f.value === home.suggestions[i].q && f.msgs === 0 && f.welcomeVisible && !f.sendDisabled) && afterStreams === beforeStreams, { fills, beforeStreams, afterStreams });
  check(suffix + ' · 去 AI 味装饰清零（composerTag/deskHead/Question/Answer/编号）', home.decorative.composerTagVisible === 0 && home.decorative.deskHeadVisible === 0 && !/Question|Answer/i.test(String(home.decorative.bodyBefore)) && !/Question|Answer/i.test(String(home.decorative.bodyAfter)) && home.decorative.welcomeVisibleNumbers.length === 0 && home.decorative.eyebrowLike.length === 0 && home.decorative.welcomeNumberishText === 0, home.decorative);
  check(suffix + ' · Milk-only 品牌位与锁定字形', home.brand.text === 'Milk' && home.brand.graphics === 0 && home.brand.childNodes.join(',') === 'H1' && /Georgia|Times New Roman/.test(home.computed.brandFont) && home.computed.brandSize === '38px', { brand: home.brand, font: home.computed.brandFont, size: home.computed.brandSize });
  check(suffix + ' · 全页可见文字对比度 ≥4.5:1（大号 ≥3:1）', cs.failures.length === 0, { checked: cs.count, enabled: cs.enabled, min: cs.min, failureCount: cs.failures.length, failures: cs.failures.slice(0, 8) });
  const badTouch = touch.filter(x => !x.pass);
  check(suffix + ' · 主控件触控目标 ≥44px', touch.length >= 9 && badTouch.length === 0, { count: touch.length, bad: badTouch });
  await closePage(h);
  return { home, contrast: cs, touch, screenshot: s };
}

async function testDesktopScores(theme) {
  mode = 'scores';
  const h = await openPage({ w: 1440, h: 900, theme, label: 'desktop-scores-' + theme });
  const p = h.page;
  const suffix = '桌面 1440×900 成绩账页 ' + (theme === 'light' ? '亮' : '暗');
  await send(p, '亮暗成绩表对比');
  await waitFinished(p);
  await scrollTo(p, '.bubble table.md', 8);
  const t = await tableDesktopMetrics(p);
  const tc = await tableContrast(p);
  const touch = await auditTouch(p);
  const cs = contrastSummary(await auditAllText(p));
  const s = await shot(p, 'design-desktop-1440-scores-' + theme + '.png');
  const light = theme === 'light';
  check(suffix + ' · 成绩表宽 760–780 且无横向溢出', t.ledger === 'score' && t.table.width >= 760 && t.table.width <= 780.5 && t.overflow === false && t.cellOverflow.length === 0 && t.tableInLog, { table: t.table, log: t.log, viewport: t.viewport, cellOverflow: t.cellOverflow, ledger: t.ledger });
  check(suffix + ' · 真实纸面三线表（surface/16px/无蓝块）', t.tableBg === (light ? 'rgb(251, 250, 245)' : 'rgb(16, 35, 63)') && t.tableRadius === '16px' && /Noto Sans SC/.test(t.tableFont) && t.bodyBefore === 'none', { bg: t.tableBg, radius: t.tableRadius, font: t.tableFont, bodyBefore: t.bodyBefore });
  const headersOk = t.ths.map(x => x.col).join(',') === 'song,diff,req,rate,score' && t.ths.filter(x => ['req', 'rate', 'score'].includes(x.col)).every(x => x.align === 'right') && t.ths.find(x => x.col === 'song').align === 'left';
  check(suffix + ' · 表头列角色正确且数值列右对齐', headersOk, t.ths);
  const cell = (r, col) => r.cells.find(c => c.col === col);
  const rowsOk = t.rows.length === 5 && t.rows.every(r => r.display === 'table-row' && r.rect.height >= 44 && r.cursor === 'default' && ['req', 'rate', 'score'].every(col => cell(r, col).align === 'right') && cell(r, 'song').align === 'left') && t.rows.every(r => r.stamp);
  check(suffix + ' · 五行行高/对齐/非交互默认光标', rowsOk, t.rows.map(r => ({ h: r.rect.height, cursor: r.cursor, aligns: r.cells.map(c => c.col + ':' + c.align).join(' ') })));
  const styles = { score: [18, 700], req: [14.5, 700], rate: [15.5, 700], song: [15.5, 600] };
  const typeOk = t.rows.every(r => Object.entries(styles).every(([col, v]) => { const c = cell(r, col); return Math.abs(c.valueFontSize - v[0]) < 0.05 && c.valueFontWeight === v[1] && (/Noto Serif SC/.test(c.valueFontFamily) === (col === 'song')) && (col === 'song' || /Bahnschrift/.test(c.valueFontFamily)); }));
  check(suffix + ' · 曲名衬线 15.5/600，数值 Bahnschrift 字阶 18/14.5/15.5 + 700', typeOk, t.rows[0].cells.map(c => ({ col: c.col, font: c.valueFontFamily.split(',')[0], size: c.valueFontSize, weight: c.valueFontWeight })));
  const stampsOk = t.rows.length === 5 && t.rows[0].stamp.text === 'SSS+' && t.rows[0].stamp.isTop && t.rows[1].stamp.text === 'SSS' && t.rows[1].stamp.isTop && t.rows.slice(2).every(r => !r.stamp.isTop) && t.rows.every(r => r.stamp.fontSize >= 12.5 && r.stamp.fontWeight === 700 && /达成率 .* 对应评级/.test(r.stamp.title));
  check(suffix + ' · 评级章完整（SSS+/SSS 实底 IKB，其余描边，≥12.5px）', stampsOk, t.rows.map(r => ({ text: r.stamp.text, top: r.stamp.isTop, fs: r.stamp.fontSize, bg: r.stamp.bg, title: r.stamp.title })));
  const diffClasses = t.rows.map(r => cell(r, 'diff').classes.split(' ').find(c => c.startsWith('diff-')));
  check(suffix + ' · 五档难度签全部实色呈现', diffClasses.join(',') === 'diff-master,diff-remaster,diff-expert,diff-advanced,diff-basic', diffClasses);
  const tagFail = tc.uniqueTags.filter(x => x.contrast < 4.5); const stampFail = tc.uniqueStamps.filter(x => x.contrast < 4.5);
  const topMin = Math.min(...tc.stamps.filter(x => x.isTop).map(x => x.contrast));
  check(suffix + ' · 难度签与评级章对比度（含 SSS+/SSS）≥4.5:1', tc.uniqueTags.length === 5 && tc.uniqueStamps.length === 5 && tagFail.length === 0 && stampFail.length === 0, { minAll: Math.min(...tc.uniqueTags.map(x => x.contrast), ...tc.uniqueStamps.map(x => x.contrast)), tags: tc.uniqueTags, stamps: tc.uniqueStamps });
  check(suffix + ' · 最高评级章对比度 ≥8:1', topMin >= 8, { topMin, topStamps: tc.stamps.filter(x => x.isTop).map(x => ({ text: x.text, contrast: x.contrast, fg: x.fg, bg: x.bg })) });
  check(suffix + ' · 全页可见文字对比度 ≥4.5:1', cs.failures.length === 0, { checked: cs.count, min: cs.min, failures: cs.failures.slice(0, 8) });
  const badTouch = touch.filter(x => !x.pass);
  check(suffix + ' · 成绩回答内复制按钮与全部主控件均 ≥44px', touch.length >= 4 && badTouch.length === 0 && touch.some(x => /meta/.test(x.cls) || /^复制/.test(x.text)) && touch.every(x => x.pass), { count: touch.length, bad: badTouch, buttons: touch.map(x => ({ id: x.id, cls: x.cls, text: x.text, w: x.rect.width, h: x.rect.height })) });
  await closePage(h);
  return { metrics: t, contrast: tc, textContrast: cs, screenshot: s };
}

async function testBoundary(theme) {
  mode = 'boundary';
  const h = await openPage({ w: 1440, h: 900, theme, label: 'desktop-boundary-' + theme });
  const p = h.page;
  const suffix = '边界样例 1440×900 ' + (theme === 'light' ? '亮' : '暗');
  await send(p, '评级阈值与负例');
  await waitFinished(p);
  const tc = await tableContrast(p);
  const t = await tableDesktopMetrics(p);
  const all = { ...await p.evaluate(() => ({ stamps: [...document.querySelectorAll('.bubble table.md')[0].querySelectorAll('tbody tr')].map(tr => tr.querySelector('.rankStamp')?.textContent || null), ledger: document.querySelector('.bubble table.md').dataset.ledger, tableCount: document.querySelectorAll('.bubble table.md').length })) };
  const expected = ['C', 'B', 'BB', 'BBB', 'A', 'AA', 'AAA', 'S', 'S+', 'SS', 'SS+', 'SSS', 'SSS+', 'SSS+', null, null];
  const cs = contrastSummary(await auditAllText(p));
  check(suffix + ' · [50,101] 阈值逐档盖章，越界不盖', JSON.stringify(all.stamps) === JSON.stringify(expected), { actual: all.stamps, expected });
  check(suffix + ' · 13 个不同评级章与全部五档签对比度 ≥4.5:1', tc.uniqueStamps.length === 13 && tc.uniqueTags.length === 5 && tc.uniqueStamps.every(x => x.contrast >= 4.5) && tc.uniqueTags.every(x => x.contrast >= 4.5), { minStamp: Math.min(...tc.uniqueStamps.map(x => x.contrast)), minTag: Math.min(...tc.uniqueTags.map(x => x.contrast)), stamps: tc.uniqueStamps });
  check(suffix + ' · 13 档中仅 SSS/SSS+（3 行）使用实底', tc.stamps.length === 14 && tc.stamps.filter(x => x.isTop).map(x => x.text).join(',') === 'SSS,SSS+,SSS+', tc.stamps.filter(x => x.isTop).map(x => ({ text: x.text, bg: x.bg, contrast: x.contrast })));
  const topMin = Math.min(...tc.stamps.filter(x => x.isTop).map(x => x.contrast));
  check(suffix + ' · 最高档印章对比度 ≥8:1', topMin >= 8, { topMin });
  check(suffix + ' · 边界表无溢出且全页文字对比达标', !t.overflow && cs.failures.length === 0, { overflow: t.overflow, textMin: cs.min, failures: cs.failures.slice(0, 6) });
  await closePage(h);
  return { actual: all.stamps, contrast: tc, textContrast: cs };
}

async function testDesktopMixed(theme) {
  mode = 'mixed';
  const h = await openPage({ w: 1440, h: 900, theme, label: 'desktop-mixed-' + theme });
  const p = h.page;
  const suffix = '桌面对话完整态 ' + theme;
  await send(p, '把验算和代码一起给我');
  await waitFinished(p);
  await scrollTo(p, '.code:not(.calc)', 10);
  const cs = contrastSummary(await auditAllText(p));
  const touch = await auditTouch(p);
  const m = await p.evaluate(() => {
    const rect = el => { const r = el.getBoundingClientRect(); return { left: +r.left.toFixed(2), top: +r.top.toFixed(2), right: +r.right.toFixed(2), bottom: +r.bottom.toFixed(2), width: +r.width.toFixed(2), height: +r.height.toFixed(2) }; };
    const code = document.querySelector('.code:not(.calc)'), calc = document.querySelector('.code.calc');
    const cs = el => el ? getComputedStyle(el) : null;
    const info = el => el ? { rect: rect(el), bg: cs(el).backgroundColor, color: cs(el).color, radius: cs(el).borderRadius, overflow: el.scrollWidth > el.clientWidth + 1, scrollWidth: el.scrollWidth, clientWidth: el.clientWidth } : null;
    const body = document.querySelector('.msg.bot .body');
    const prose = [...document.querySelectorAll('.msg.bot .bubble > div, .msg.bot .bubble p')].find(el => /单曲 Rating 示例/.test(el.innerText || ''));
    return {
      proseFound: !!prose,
      proseFont: prose ? cs(prose).fontFamily : '<missing>',
      code: info(code), calc: info(calc), codePre: code ? info(code.querySelector('pre')) : null, codeBar: code ? info(code.querySelector('.codeBar')) : null, calcBar: calc ? info(calc.querySelector('.codeBar')) : null,
      codeLang: code ? { text: code.querySelector('.codeLang').innerText.trim(), color: cs(code.querySelector('.codeLang')).color, bg: cs(code.querySelector('.codeLang')).backgroundColor } : null,
      calcPre: calc ? info(calc.querySelector('pre')) : null,
      blockquote: document.querySelector('.bubble blockquote') ? info(document.querySelector('.bubble blockquote')) : null,
      link: document.querySelector('.bubble a') ? { text: document.querySelector('.bubble a').innerText.trim(), href: document.querySelector('.bubble a').getAttribute('href'), color: cs(document.querySelector('.bubble a')).color } : null,
      bodyBefore: getComputedStyle(body, '::before').content, bodyAfter: getComputedStyle(body, '::before').display,
      avatar: document.querySelector('.msg.bot .avatar') ? { text: document.querySelector('.msg.bot .avatar').innerText.trim(), bg: cs(document.querySelector('.msg.bot .avatar')).backgroundColor, color: cs(document.querySelector('.msg.bot .avatar')).color, radius: cs(document.querySelector('.msg.bot .avatar')).borderRadius } : null,
      bodyFont: cs(document.querySelector('.msg.bot .body')).fontFamily,
      bubbleFont: cs(document.querySelector('.msg.bot .bubble')).fontFamily,
      headings: [...document.querySelectorAll('.msg.bot .bubble h1,.msg.bot .bubble h2,.msg.bot .bubble h3,.msg.bot .bubble h4')].map(h => ({ tag: h.tagName, text: h.innerText.trim(), font: cs(h).fontFamily })),
      docSW: document.documentElement.scrollWidth, viewportW: innerWidth, tables: document.querySelectorAll('.bubble table.md').length, codeCopies: [...document.querySelectorAll('.codeCopy')].map(rect), toolFail: document.querySelector('.tool.fail')?.innerText.trim() || null, toolReason: document.querySelector('.toolReason')?.innerText.trim() || null, finishHint: document.querySelector('.finishHint')?.innerText.trim() || null, retryWhole: !!document.querySelector('.retryWhole')
    };
  });
  const s = await shot(p, 'design-desktop-1440-mixed-' + theme + '.png');
  const light = theme === 'light';
  check(suffix + ' · 真代码深墨卡 / 验算纸浅洗蓝卡 / 无实心蓝条', !!m.code && !!m.calc && m.code.bg === (light ? 'rgb(10, 31, 61)' : 'rgb(3, 11, 24)') && m.codeBar.bg === 'rgba(0, 0, 0, 0)' && m.calcBar.bg === 'rgba(0, 0, 0, 0)' && m.calc.bg === (light ? 'rgb(223, 231, 244)' : 'rgb(20, 43, 77)') && m.code.radius === '18px', { code: m.code, codeBar: m.codeBar, calc: m.calc, calcBar: m.calcBar });
  check(suffix + ' · 回答正文衬线、h2/h3/h4 无衬线、正文前无 Question/Answer、头像为咪', m.bodyBefore === 'none' && /Noto Serif SC/.test(m.bubbleFont) && m.proseFound && /Noto Serif SC/.test(m.proseFont) && m.headings.length === 3 && m.headings.every(h => /Noto Sans SC/.test(h.font)) && m.avatar && m.avatar.text === '咪' && m.avatar.radius === '10px', { bodyBefore: m.bodyBefore, bubbleFont: m.bubbleFont, proseFound: m.proseFound, proseFont: m.proseFont, headings: m.headings, avatar: m.avatar, toolFail: m.toolFail, toolReason: m.toolReason, finishHint: m.finishHint });
  check(suffix + ' · 工具失败原因链与整体重试仍在（行为未丢失）', !!m.toolFail && /B 站搜索暂时不可用/.test(m.toolReason || '') && m.retryWhole === true && /部分|不完整|重试/.test((m.finishHint || '') + (m.toolFail || '')), { toolFail: m.toolFail, toolReason: m.toolReason, finishHint: m.finishHint, retryWhole: m.retryWhole });
  check(suffix + ' · 代码/引用/链接等全页文字对比度 ≥4.5:1', cs.failures.length === 0, { checked: cs.count, min: cs.min, failures: cs.failures.slice(0, 8), codeLang: m.codeLang, link: m.link });
  const bad = touch.filter(x => !x.pass);
  check(suffix + ' · 复制/整体重试/代码复制/发送等触控目标 ≥44px', touch.length >= 7 && bad.length === 0 && m.codeCopies.length === 2 && m.codeCopies.every(r => r.height >= 44 && r.width >= 44), { count: touch.length, bad, codeCopies: m.codeCopies, buttons: touch.map(x => ({ id: x.id, cls: x.cls, text: x.text, w: x.rect.width, h: x.rect.height })) });
  check(suffix + ' · 完整回答无横向溢出', m.docSW <= 1440 && (!m.code || !m.code.overflow) && (!m.codePre || true), { docSW: m.docSW, code: m.code, calc: m.calc, tables: m.tables });
  await closePage(h);
  return { metrics: m, contrast: cs, touch, screenshot: s };
}

async function testLong(w, hgt, theme, label) {
  mode = 'long';
  const h = await openPage({ w, h: hgt, theme, label });
  const p = h.page;
  await send(p, '长曲名/多列表格极端态');
  await waitFinished(p);
  await scrollTo(p, '.bubble table.md', 8);
  const m = await p.evaluate(() => {
    const rect = el => { const r = el.getBoundingClientRect(); return { left: +r.left.toFixed(2), top: +r.top.toFixed(2), right: +r.right.toFixed(2), bottom: +r.bottom.toFixed(2), width: +r.width.toFixed(2), height: +r.height.toFixed(2) }; };
    const log = document.querySelector('#log'), tables = [...document.querySelectorAll('.bubble table.md')];
    const linfo = tables.map((t, index) => {
      const lr = log.getBoundingClientRect(), tr = t.getBoundingClientRect(), wrap = t.closest('.tableScroll'), region = t.closest('.tableRegion'), wr = wrap ? wrap.getBoundingClientRect() : tr, rgr = region ? region.getBoundingClientRect() : null;
      const cells = [...t.querySelectorAll('td')].map(td => { const cs = getComputedStyle(td); return { text: td.innerText.trim(), textLen: td.innerText.length, role: td.dataset.role || '', overflow: td.scrollWidth > td.clientWidth + 1, rect: rect(td), right: +td.getBoundingClientRect().right.toFixed(2), left: +td.getBoundingClientRect().left.toFixed(2), textOverflow: cs.textOverflow, overflowWrap: cs.overflowWrap, whiteSpace: cs.whiteSpace, wordBreak: cs.wordBreak }; });
      return {
        index, ledger: t.dataset.ledger || '', display: getComputedStyle(t).display, rect: rect(t), scrollWidth: t.scrollWidth, clientWidth: t.clientWidth, wide: t.classList.contains('md-wide'),
        overflow: tr.right > lr.right + 0.75 || tr.left < lr.left - 0.75, tableInLog: tr.left >= lr.left - 0.75 && tr.right <= lr.right + 0.75,
        wrapper: wrap ? { rect: rect(wrap), region: rgr ? rect(region) : null, scrollWidth: wrap.scrollWidth, clientWidth: wrap.clientWidth, scrollLeft: wrap.scrollLeft, scrollable: wrap.scrollWidth > wrap.clientWidth + 1, overflowX: getComputedStyle(wrap).overflowX, display: getComputedStyle(wrap).display, tabindex: wrap.getAttribute('tabindex'), role: wrap.getAttribute('role'), label: wrap.getAttribute('aria-label'), withinLog: wr.left >= lr.left - 0.75 && wr.right <= lr.right + 0.75, regionWithinLog: rgr ? rgr.left >= lr.left - 0.75 && rgr.right <= lr.right + 0.75 : false } : null,
        hint: region && region.querySelector('.tableHint') ? { text: region.querySelector('.tableHint').innerText.trim(), display: getComputedStyle(region.querySelector('.tableHint')).display, rect: rect(region.querySelector('.tableHint')) } : null,
        rowDisplays: [...t.querySelectorAll('tbody tr')].map(tr => getComputedStyle(tr).display), rowCount: t.querySelectorAll('tbody tr').length,
        cellsOutside: cells.filter(c => c.right > lr.right + 0.75 || c.left < lr.left - 0.75).length, cellOverflowCount: cells.filter(c => c.overflow).length,
        compactCells: cells.filter(c => c.role === 'compact' || c.role === 'metric'), maxCellRight: Math.max(...cells.map(c => c.right)), logRight: +lr.right.toFixed(2), logLeft: +lr.left.toFixed(2)
      };
    });
    const titleCell = tables[0].querySelector('tbody tr td[data-col="song"] .cellValue');
    const longCode = document.querySelector('.bubble .code');
    return { viewport: { w: innerWidth, h: innerHeight }, docSW: document.documentElement.scrollWidth, bodySW: document.body.scrollWidth, log: rect(log), tables: linfo, title: { text: titleCell.innerText.trim(), rect: rect(titleCell), height: rect(titleCell).height, lines: Math.round(rect(titleCell).height / parseFloat(getComputedStyle(titleCell).lineHeight)) }, code: { scrollWidth: longCode.scrollWidth, clientWidth: longCode.clientWidth, overflow: longCode.scrollWidth > longCode.clientWidth + 1 } };
  });
  const cs = contrastSummary(await auditAllText(p));
  const touch = await auditTouch(p);
  const s = await shot(p, 'design-' + (w === 1440 ? 'desktop-1440' : 'mobile-390') + '-long-' + theme + '.png');
  let wideScroll = null, wideRightShot = null;
  if (w === 1440) {
    const before = await p.evaluate(() => { const wrap = document.querySelector('.tableScroll.is-wide'), t = wrap.querySelector('table'), first = t.querySelector('tbody tr td:first-child'), r = first.getBoundingClientRect(); return { firstLeft: +r.left.toFixed(2), firstTop: +r.top.toFixed(2), scrollLeft: wrap.scrollLeft }; });
    await p.evaluate(() => { const wrap = document.querySelector('.tableScroll.is-wide'); wrap.scrollLeft = wrap.scrollWidth; });
    await sleep(140);
    wideScroll = await p.evaluate(before => {
      const rect = el => { const r = el.getBoundingClientRect(); return { left: +r.left.toFixed(2), top: +r.top.toFixed(2), right: +r.right.toFixed(2), bottom: +r.bottom.toFixed(2), width: +r.width.toFixed(2), height: +r.height.toFixed(2) }; };
      const wrap = document.querySelector('.tableScroll.is-wide'), t = wrap.querySelector('table'), wr = wrap.getBoundingClientRect(), log = document.querySelector('#log').getBoundingClientRect();
      const first = t.querySelector('tbody tr td:first-child'), fr = first.getBoundingClientRect();
      const heads = [...t.querySelectorAll('thead th')].map(th => ({ text: th.innerText.trim(), rect: rect(th), visibleInside: th.getBoundingClientRect().left >= wr.left - 0.75 && th.getBoundingClientRect().right <= wr.right + 0.75 }));
      const cells = [...t.querySelectorAll('tbody tr:first-child td')].map(td => ({ text: td.innerText.trim().slice(0, 24), role: td.dataset.role || '', rect: rect(td), insideWrap: td.getBoundingClientRect().left >= wr.left - 0.75 && td.getBoundingClientRect().right <= wr.right + 0.75 }));
      return {
        before, scrollLeft: wrap.scrollLeft, maxScroll: wrap.scrollWidth - wrap.clientWidth, wrap: rect(wrap), wrapWithinLog: wr.left >= log.left - 0.75 && wr.right <= log.right + 0.75, region: rect(t.closest('.tableRegion')),
        first: { rect: rect(first), position: getComputedStyle(first).position, left: +fr.left.toFixed(2), top: +fr.top.toFixed(2), stickyHeld: Math.abs(fr.left - before.firstLeft) <= 1.5 && Math.abs(fr.top - before.firstTop) <= 1.5 && Math.abs(fr.left - wr.left) <= 2 },
        headers: heads, cells, lastHeader: heads[heads.length - 1], lastCell: cells[cells.length - 1],
        hint: { text: t.closest('.tableRegion').querySelector('.tableHint').innerText.trim(), display: getComputedStyle(t.closest('.tableRegion').querySelector('.tableHint')).display }
      };
    }, before);
    wideRightShot = await shot(p, 'design-desktop-1440-long-wide-right-' + theme + '.png');
    // 跨断点：桌面 → 手机时撤销滚动区；再回桌面时恢复键盘可达的 region。
    await p.setViewport({ width: 390, height: 844 });
    await p.waitForFunction(() => !document.querySelector('.tableScroll.is-wide') && !document.querySelector('.tableRegion') && document.documentElement.scrollWidth <= 390.5, { timeout: 3000 });
    const resizeNarrow = await p.evaluate(() => {
      const t = document.querySelectorAll('.bubble table.md')[1], lr = document.querySelector('#log').getBoundingClientRect(), tr = t.getBoundingClientRect();
      return { docSW: document.documentElement.scrollWidth, hasRegion: !!t.closest('.tableRegion'), hasWrap: !!t.closest('.tableScroll'), wide: t.classList.contains('md-wide'), display: getComputedStyle(t).display, rowDisplays: [...t.querySelectorAll('tbody tr')].map(r => getComputedStyle(r).display), tableInLog: tr.left >= lr.left - 0.75 && tr.right <= lr.right + 0.75, cellOverflow: [...t.querySelectorAll('td')].filter(td => td.scrollWidth > td.clientWidth + 1).length, focusable: [...document.querySelectorAll('.bubble [tabindex="0"], .bubble [role="region"]')].length };
    });
    check('跨断点 ' + theme + ' · 桌面→手机后宽表回退账行，不留不可滚的假 region/tab 停靠', !resizeNarrow.hasRegion && !resizeNarrow.hasWrap && !resizeNarrow.wide && resizeNarrow.display === 'block' && resizeNarrow.rowDisplays.length === 2 && resizeNarrow.rowDisplays.every(d => d === 'block') && resizeNarrow.docSW <= 391 && resizeNarrow.tableInLog && resizeNarrow.cellOverflow === 0 && resizeNarrow.focusable === 0, resizeNarrow);
    await p.setViewport({ width: 1440, height: 900 });
    await p.waitForFunction(() => { const t = document.querySelectorAll('.bubble table.md')[1], w = t && t.closest('.tableScroll.is-wide'), r = t && t.closest('.tableRegion'); return !!(w && r && w.scrollWidth > w.clientWidth + 1 && w.getAttribute('tabindex') === '0'); }, { timeout: 3000 });
    const resizeWide = await p.evaluate(() => {
      const t = document.querySelectorAll('.bubble table.md')[1], w = t.closest('.tableScroll.is-wide'), r = t.closest('.tableRegion'), tr = r.getBoundingClientRect(), lr = document.querySelector('#log').getBoundingClientRect(), hint = r.querySelector('.tableHint');
      return { wrap: !!w, region: !!r, wide: t.classList.contains('md-wide'), tabindex: w.getAttribute('tabindex'), role: w.getAttribute('role'), label: w.getAttribute('aria-label'), overflowX: getComputedStyle(w).overflowX, scrollable: w.scrollWidth > w.clientWidth + 1, withinLog: tr.left >= lr.left - 0.75 && tr.right <= lr.right + 0.75, hint: hint ? hint.innerText.trim() : '', hintDisplay: hint ? getComputedStyle(hint).display : '' };
    });
    check('跨断点 ' + theme + ' · 手机→桌面后宽表恢复滚动区、键盘可达与横滑提示', resizeWide.wrap && resizeWide.region && resizeWide.wide && resizeWide.tabindex === '0' && resizeWide.role === 'region' && /8 列/.test(resizeWide.label) && resizeWide.overflowX === 'auto' && resizeWide.scrollable && resizeWide.withinLog && /8 列/.test(resizeWide.hint) && resizeWide.hintDisplay !== 'none', resizeWide);
  }
  if (w === 390) {
    await scrollTo(p, '.bubble table.md:nth-of-type(2)', 8);
    await sleep(100);
  }
  let multi = null;
  if (w === 390) {
    await scrollTo(p, '.msg.bot .bubble > div:nth-of-type(3)', 8).catch(() => {});
    await scrollTo(p, '.bubble table.md:nth-of-type(2)', 8);
    multi = await shot(p, 'design-mobile-390-multicol-' + theme + '.png');
    await scrollTo(p, '.bubble .code', 8);
    await shot(p, 'design-mobile-390-long-code-' + theme + '.png');
  }
  const prefix = w === 1440 ? '桌面 1440×900' : '手机 390×844';
  const first = m.tables[0], wide = m.tables[1], desktop = w === 1440;
  const titleOk = m.docSW <= w + 1 && m.tables.length === 2 && m.title.rect.right <= m.log.right + 0.75 && m.title.rect.left >= m.log.left - 0.75 && first.cellOverflowCount === 0 && wide.cellOverflowCount === 0;
  const desktopWrapOk = !desktop || (wide.wide && wide.display === 'table' && wide.wrapper && wide.wrapper.withinLog && wide.wrapper.regionWithinLog && wide.wrapper.overflowX === 'auto' && wide.wrapper.scrollable && wide.wrapper.scrollWidth > wide.wrapper.clientWidth && wide.rect.width > wide.wrapper.clientWidth && wide.wrapper.tabindex === '0' && wide.wrapper.role === 'region' && /8 列/.test(wide.wrapper.label) && wide.hint && wide.hint.display !== 'none' && /8 列/.test(wide.hint.text));
  const compactTexts = wide.compactCells.map(c => c.text);
  const atomOk = !desktop || (wide.compactCells.length >= 10 && wide.compactCells.every(c => c.whiteSpace === 'nowrap') && compactTexts.includes('舞萌DX 2026') && compactTexts.includes('2026-12-24') && compactTexts.includes('02:59') && wide.rect.height <= 340);
  check(prefix + ' 长文本/多列 · 文档不横溢，未知六列以上宽表只在纸页内滚动，日期/版本/时长原子列不折断', titleOk && desktopWrapOk && atomOk, { docSW: m.docSW, viewport: m.viewport, tables: m.tables.map(t => ({ ledger: t.ledger, wide: t.wide, display: t.display, rect: t.rect, wrapper: t.wrapper, hint: t.hint, height: t.rect.height, cellOverflowCount: t.cellOverflowCount, compactCount: t.compactCells.length, atoms: t.compactCells.slice(0, 14).map(c => c.text + ':' + c.whiteSpace + ':' + c.rect.height) })), title: m.title, code: m.code });
  const wideScrollOk = !desktop || (wideScroll && wideScroll.maxScroll > 100 && wideScroll.scrollLeft > wideScroll.maxScroll - 3 && wideScroll.first.position === 'sticky' && wideScroll.first.stickyHeld && wideScroll.lastHeader.text === '时长' && wideScroll.lastHeader.visibleInside && wideScroll.lastCell.insideWrap && wideScroll.wrapWithinLog && wideScroll.hint.display !== 'none' && !!wideRightShot);
  check(prefix + ' 长文本/多列 · 八列宽表可键盘/指针横滑到底，末列 BPM/时长完整可达且首列粘滞不漂移', wideScrollOk, { wideScroll, wideRightShot });
  check(prefix + ' 长文本/多列 · 已识别表保留 role，未知八列表回退不伪装账行', first.ledger === 'score' && first.rowCount === 2 && first.tableInLog && wide.ledger === '' && wide.rowCount === 2 && wide.cellOverflowCount === 0 && (desktop ? wide.wide && wide.wrapper && wide.wrapper.withinLog : !wide.wide && wide.wrapper === null && wide.rowDisplays.every(d => d === 'block') && !wide.overflow && wide.cellsOutside === 0), { first, second: wide });
  check(prefix + ' 长文本/多列 · 文字对比度与 44px 控件不退化', cs.failures.length === 0 && touch.every(x => x.pass), { textMin: cs.min, textFailures: cs.failures.slice(0, 5), touchBad: touch.filter(x => !x.pass) });
  await closePage(h);
  return { metrics: m, contrast: cs, touch, screenshot: s, multi, wideScroll, wideRightShot };
}

async function testMobileHome(theme) {
  const h = await openPage({ w: 390, h: 844, theme, label: 'mobile-home-' + theme });
  const p = h.page;
  const home = await homeMetrics(p);
  const cs = contrastSummary(await auditAllText(p));
  const touch = await auditTouch(p);
  const s = await shot(p, 'design-mobile-390-home-' + theme + '.png');
  const prefix = '手机 390×844 首页 ' + (theme === 'light' ? '亮' : '暗');
  const last = home.suggestions[home.suggestions.length - 1];
  const allFirst = home.suggestions.length === 5 && home.suggestions.every(x => x.visible && x.rect.top >= 0 && x.rect.bottom <= Math.min(844, home.rects.composer.top) && x.rect.left >= 0 && x.rect.right <= 390);
  check(prefix + ' · 五条示例 5/5 完整位于首屏且不被输入坞遮挡', allFirst && last.rect.bottom <= home.rects.composer.top && home.suggestions.every(x => x.desc && x.descInside && !x.descClipped), { composerTop: home.rects.composer.top, suggestions: home.suggestions.map(x => ({ label: x.label, top: x.rect.top, bottom: x.rect.bottom, clipped: x.descClipped })) });
  check(prefix + ' · 无横向溢出、纸页圆角 24 与紧凑桌垫', home.doc.sw <= 390 && home.rects.main.radius === undefined && home.computed.mainRadius === '24px' && home.computed.mainBg === (theme === 'light' ? 'rgb(242, 241, 236)' : 'rgb(7, 21, 41)') && home.computed.bodyBg === (theme === 'light' ? 'rgb(10, 31, 61)' : 'rgb(3, 12, 25)'), { doc: home.doc, main: home.rects.main, radius: home.computed.mainRadius, mainBg: home.computed.mainBg, bodyBg: home.computed.bodyBg });
  check(prefix + ' · 去 AI 味装饰清零且 Milk-only 品牌位成立', home.decorative.composerTagVisible === 0 && home.decorative.deskHeadVisible === 0 && !/Question|Answer/i.test(String(home.decorative.bodyBefore)) && home.decorative.welcomeVisibleNumbers.length === 0 && home.brand.text === 'Milk' && home.brand.graphics === 0, { decorative: home.decorative, brand: home.brand });
  const brandC = (home.rects.brandTitle.top + home.rects.brandTitle.bottom) / 2;
  const btnCenters = home.rects.actionButtons ? home.rects.actionButtons.map(b => (b.top + b.bottom) / 2) : [];
  const alignOk = home.rects.brandTitle.left >= 12 && home.rects.brandTitle.left <= 24 && home.rects.actions && home.rects.actions.right <= 390 - 12 + 0.75 && btnCenters.length === 3 && btnCenters.every(c => Math.abs(c - brandC) <= 3) && home.rects.actions.left > home.rects.brandTitle.right;
  check(prefix + ' · Milk 与顶部按钮同一行对齐且不碰撞', alignOk, { brandTitle: home.rects.brandTitle, actions: home.rects.actions, actionButtons: home.rects.actionButtons });
  const msp = home.suggestionPanel;
  check(prefix + ' · 五条例句合为一张目录纸卡，窄屏隐藏「填入」但保留发丝分隔', msp.radius === '18px' && msp.gap === '0px' && msp.buttonRadius === '0px' && msp.buttonShadow === 'none' && msp.borderTopWidth === '1px' && msp.overflow === 'hidden' && msp.afterDisplay === 'none' && msp.dividerHeight === '1px' && msp.marginTop === '14px', msp);
  const mf = home.statusFacts.rows;
  const mFactsOk = home.statusFacts.labels.join('|') === '服务|模型|数据|版本|地区' && mf.length === 5 && [['服务', '在线', 'ok'], ['模型', 'deepseek-flash', ''], ['数据', '1817 曲 / 7455 谱', ''], ['版本', 'v1.0.0', ''], ['地区', '国服', '']].every(([label, value, tone], i) => mf[i].label === label && mf[i].value === value && mf[i].tone === tone && mf[i].bg === 'rgba(0, 0, 0, 0)' && mf[i].border === '0px' && mf[i].shadow === 'none' && mf[i].decoration === 0 && !mf[i].clipped && mf[i].bottom <= home.rects.topbar.bottom + 0.75 && mf[i].left >= 0 && mf[i].right <= 390);
  check(prefix + ' · 顶栏为 Milk + 三操作 + 两行无装饰事实信息，旧状态卡/多余小字仍清零且不溢出', mFactsOk && home.removedStatus.dock === 0 && home.removedStatus.toggle === 0 && home.removedStatus.chips === 0 && home.removedStatus.suggestionHead === 0 && home.rects.actions.top < 66 && home.rects.actions.bottom <= 65 && home.rects.topbar.bottom <= 114 && home.rects.main.top >= home.rects.topbar.bottom - 1, { facts: mf, removed: home.removedStatus, topbar: home.rects.topbar, actions: home.rects.actions, mainTop: home.rects.main.top });
  check(prefix + ' · 全页文字对比度 ≥4.5:1', cs.failures.length === 0, { checked: cs.count, min: cs.min, failures: cs.failures.slice(0, 8) });
  const bad = touch.filter(x => !x.pass);
  check(prefix + ' · 主控件触控目标 ≥44px', touch.length >= 8 && bad.length === 0, { count: touch.length, bad });
  await closePage(h);
  return { home, contrast: cs, touch, screenshot: s };
}

async function testMobileScores() {
  mode = 'scores';
  const h = await openPage({ w: 390, h: 844, theme: 'light', label: 'mobile-scores-light' });
  const p = h.page;
  await send(p, '手机成绩卡检查');
  await waitFinished(p);
  await scrollTo(p, '.bubble table.md', 6);
  await sleep(120);
  const m = await tableMobileMetrics(p);
  const tc = await tableContrast(p);
  const cs = contrastSummary(await auditAllText(p));
  const touch = await auditTouch(p);
  const jump = await p.evaluate(() => {
    const r = el => { const b = el.getBoundingClientRect(); return { left: +b.left.toFixed(2), top: +b.top.toFixed(2), right: +b.right.toFixed(2), bottom: +b.bottom.toFixed(2), width: +b.width.toFixed(2), height: +b.height.toFixed(2) }; };
    const btn = document.querySelector('#toBottom');
    if (!btn || btn.hidden) return { present: false };
    const log = document.querySelector('#log'), composer = btn.closest('.composer'), dock = composer.querySelector('.inputWrap');
    const br = r(btn), lr = r(log), cr = r(composer), dr = r(dock);
    const inter = (a, b) => {
      const left = Math.max(a.left, b.left), top = Math.max(a.top, b.top), right = Math.min(a.right, b.right), bottom = Math.min(a.bottom, b.bottom);
      return { left: +left.toFixed(2), top: +top.toFixed(2), right: +right.toFixed(2), bottom: +bottom.toFixed(2), width: +Math.max(0, right - left).toFixed(2), height: +Math.max(0, bottom - top).toFixed(2), hit: right - left > 0.5 && bottom - top > 0.5 };
    };
    const clipped = rr => ({ left: Math.max(rr.left, lr.left), top: Math.max(rr.top, lr.top), right: Math.min(rr.right, lr.right), bottom: Math.min(rr.bottom, lr.bottom) });
    const describe = el => {
      if (!el) return 'null';
      const cl = typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).join('.') : '';
      return el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + cl + (el.classList.contains('rankStamp') || el.classList.contains('cellValue') ? ' “' + (el.innerText || '').trim() + '”' : '');
    };
    const points = [];
    const xs = [br.left + 1, br.left + br.width / 4, br.left + br.width / 2, br.left + br.width * 3 / 4, br.right - 1];
    const ys = [br.top + 1, br.top + br.height / 2, br.bottom - 1];
    for (const x of xs) for (const y of ys) points.push({ x: +x.toFixed(2), y: +y.toFixed(2) });
    const stack = points.map(pt => {
      const els = document.elementsFromPoint(pt.x, pt.y);
      return { pt, top: els.length ? describe(els[0]) : null, under: els.filter(el => el !== btn && !btn.contains(el)).map(describe) };
    });
    const underContent = [...new Set(stack.flatMap(s => s.under))];
    const rows = [...document.querySelectorAll('.bubble table.md tbody tr')];
    const lastRow = rows[rows.length - 1];
    const cells = lastRow ? [...lastRow.querySelectorAll('td')].map(td => {
      const rr = r(td);
      return { col: td.dataset.col || null, rect: rr, clipped: clipped(rr), intersectsButton: inter(rr, br).hit, visibleIntersectsButton: inter(clipped(rr), br).hit, pointedUnder: stack.some(s => s.under.some(d => d.includes('td'))) };
    }) : [];
    const stamps = [...document.querySelectorAll('.rankStamp')].map(el => { const rr = r(el); return { text: el.innerText.trim(), rect: rr, clipped: clipped(rr), intersectsButton: inter(rr, br).hit, visibleIntersectsButton: inter(clipped(rr), br).hit }; });
    const msgs = [...document.querySelectorAll('.msg')].map(el => { const rr = r(el); return { who: el.classList.contains('user') ? 'user' : 'bot', rect: rr, clipped: clipped(rr), intersectsButton: inter(rr, br).hit, visibleIntersectsButton: inter(clipped(rr), br).hit }; });
    const tables = [...document.querySelectorAll('.bubble table.md')].map(el => { const rr = r(el); return { rect: rr, clipped: clipped(rr), intersectsButton: inter(rr, br).hit, visibleIntersectsButton: inter(clipped(rr), br).hit }; });
    const cellValueEls = [...document.querySelectorAll('.bubble td .cellValue, .bubble td .cellLabel')].map(el => { const rr = r(el); return { text: (el.innerText || '').trim(), rect: rr, clipped: clipped(rr), intersectsButton: inter(rr, br).hit, visibleIntersectsButton: inter(clipped(rr), br).hit }; }).filter(x => x.intersectsButton || x.visibleIntersectsButton);
    const logCS = getComputedStyle(log);
    return {
      present: true, button: br, log: lr, composer: cr, dock: dr, buttonText: btn.innerText.trim(), canJump: log.classList.contains('can-jump'), maskImage: logCS.maskImage || logCS.webkitMaskImage || '',
      buttonAboveLogBottom: +(lr.bottom - br.top).toFixed(2), buttonToDockGap: +(dr.top - br.bottom).toFixed(2),
      composerButton: inter(br, cr), buttonDock: inter(br, dr), scrollTop: log.scrollTop,
      lastRow: { rect: r(lastRow), clipped: clipped(r(lastRow)), intersectsButton: inter(r(lastRow), br).hit, visibleIntersectsButton: inter(clipped(r(lastRow)), br).hit },
      cells, stamps, msgs, tables, cellValueEls, sampleCount: points.length, underContent,
      anyFullIntersection: cells.some(c => c.intersectsButton) || stamps.some(s => s.intersectsButton) || msgs.some(x => x.intersectsButton) || tables.some(x => x.intersectsButton),
      anyVisibleIntersection: cells.some(c => c.visibleIntersectsButton) || stamps.some(s => s.visibleIntersectsButton) || msgs.some(x => x.visibleIntersectsButton) || tables.some(x => x.visibleIntersectsButton) || cellValueEls.length > 0,
      stack
    };
  });
  report.jumpAudit = jump;
  const s = await shot(p, 'design-mobile-390-scores-light.png');
  await p.evaluate(() => { const log = document.querySelector('#log'); log.scrollTop = log.scrollHeight; });
  await sleep(120);
  const touchBottom = await auditTouch(p);
  const bottomState = await p.evaluate(() => { const log = document.querySelector('#log'), cs = getComputedStyle(log); return { canJump: log.classList.contains('can-jump'), maskImage: cs.maskImage || cs.webkitMaskImage || '', atBottom: log.scrollHeight - log.scrollTop - log.clientHeight < 2 }; });
  const prefix = '手机 390×844 成绩卡';
  check(prefix + ' · 五条 tr 均为 grid 且带两列指标 areas', m.ledger === 'score' && m.rows.length === 5 && m.rows.every(r => r.display === 'grid' && /song/.test(r.gridTemplateAreas) && /score/.test(r.gridTemplateAreas) && /rate/.test(r.gridTemplateAreas)), { ledger: m.ledger, rows: m.rows.map(r => ({ display: r.display, cols: r.gridTemplateColumns, areas: r.gridTemplateAreas })) });
  check(prefix + ' · 滚动到表首后 ≥3 条完整账行同屏', m.fullRows.length >= 3, { fullRows: m.fullRows.length, log: m.log, composerTop: m.viewport.composerTop, rows: m.rows.map(r => ({ i: r.index, display: r.display, top: r.rect.top, bottom: r.rect.bottom, full: r.fullyVisible, required: r.required, layoutOk: r.layoutOk })) });
  const fontChecks = m.rows.map(r => { const c = col => r.cells.find(x => x.col === col); return { song: [c('song').valueFontSize, c('song').valueFontWeight], diff: [c('diff').valueFontSize, c('diff').valueFontWeight], req: [c('req').valueFontSize, c('req').valueFontWeight], rate: [c('rate').valueFontSize, c('rate').valueFontWeight], score: [c('score').valueFontSize, c('score').valueFontWeight] }; });
  const styleOk = m.rows.every((r, i) => fontChecks[i].song[0] === 17 && fontChecks[i].song[1] === 700 && fontChecks[i].score[0] === 28 && fontChecks[i].score[1] === 700 && fontChecks[i].rate[0] === 19 && fontChecks[i].rate[1] === 700 && fontChecks[i].req[0] === 14 && fontChecks[i].req[1] === 700 && fontChecks[i].diff[0] === 12 && fontChecks[i].diff[1] === 700 && /Noto Serif SC/.test(r.cells.find(x => x.col === 'song').valueFontFamily) && /Bahnschrift/.test(r.cells.find(x => x.col === 'score').valueFontFamily));
  check(prefix + ' · 曲名 17/700 衬线，Rating 28/700 Bahnschrift，达成率 19/700', styleOk, { fontChecks, families: m.rows[0].cells.map(c => ({ col: c.col, valueFontFamily: c.valueFontFamily, valueFontSize: c.valueFontSize, valueFontWeight: c.valueFontWeight, fontSize: c.fontSize, fontWeight: c.fontWeight })) });
  const borderColors = m.rows.map(r => r.borderTopColor), insetSpines = m.rows.filter(r => /inset/.test(r.boxShadow));
  check(prefix + ' · 账卡去掉左侧色条，改用整圈难度色描边（五行五色、无 inset 阴影、难度签仍是唯一色源）', borderColors.length === 5 && new Set(borderColors).size === 5 && insetSpines.length === 0, { borderColors, boxShadows: m.rows.map(r => r.boxShadow), insetSpines: insetSpines.map(r => r.index) });
  const reqVisible = m.rows.every(r => { const c = r.cells.find(x => x.col === 'req'); return c.labelDisplay !== 'none' && c.label.includes('定数'); });
  const rateVisible = m.rows.every(r => { const c = r.cells.find(x => x.col === 'rate'); return c.labelDisplay !== 'none' && c.label.includes('达成率'); });
  const scoreLabel = m.rows.every(r => { const c = r.cells.find(x => x.col === 'score'); return c.label.length > 0 && /单曲 Rating|评分/.test(c.label) && c.valueFontSize === 28; });
  check(prefix + ' · 曲名/难度/定数/达成率/Rating 均有可见标签与值，字段不重叠不溢出', reqVisible && rateVisible && scoreLabel && m.rows.every(r => r.required && r.layoutOk && r.cells.every(c => c.tdInsideRow && c.valueInsideTd && !c.valueOverflow)), { reqVisible, rateVisible, scoreLabel, firstRow: m.rows[0].cells.map(c => ({ col: c.col, label: c.label, labelDisplay: c.labelDisplay, text: c.text, rect: c.rect, valueRect: c.valueRect, overflow: c.valueOverflow })), badRows: m.rows.filter(r => !r.layoutOk).map(r => ({ i: r.index, cells: r.cells.filter(c => !c.tdInsideRow || !c.valueInsideTd || c.valueOverflow).map(c => c.col + ':' + c.text), stamp: r.stamp })) });
  const stampOk = m.rows.every(r => r.stamp && r.stamp.insideRow && r.stamp.inRateCell && r.stamp.fontSize >= 12 && r.stamp.fontWeight === 700 && r.stamp.title.includes('对应评级'));
  const stampViewOk = m.fullRows.every(r => r.stamp.insideViewport);
  const topOk = m.rows[0].stamp.isTop && m.rows[1].stamp.isTop && m.rows.slice(2).every(r => !r.stamp.isTop);
  check(prefix + ' · 五个评级章完整落在达成率格内、≥12px 且仅 SSS/SSS+ 实底', stampOk && topOk && stampViewOk, { stampOk, topOk, stampViewOk, stamps: m.rows.map(r => ({ text: r.stamp.text, top: r.stamp.isTop, fontSize: r.stamp.fontSize, fontWeight: r.stamp.fontWeight, bg: r.stamp.bg, insideRow: r.stamp.insideRow, inRate: r.stamp.inRateCell, insideViewport: r.stamp.insideViewport, title: r.stamp.title, rect: r.stamp.rect })), fullRows: m.fullRows.map(r => r.index) });
  check(prefix + ' · 无横向溢出且文档宽度等于视口', m.docSW <= 390 && !m.overflow, { docSW: m.docSW, tableScrollWidth: m.tableScrollWidth, tableClientWidth: m.tableClientWidth, log: m.log, table: m.table });
  check(prefix + ' · 难度签/评级章与全页文字对比度 ≥4.5:1', tc.uniqueTags.every(x => x.contrast >= 4.5) && tc.uniqueStamps.every(x => x.contrast >= 4.5) && cs.failures.length === 0, { minTag: Math.min(...tc.uniqueTags.map(x => x.contrast)), minStamp: Math.min(...tc.uniqueStamps.map(x => x.contrast)), textMin: cs.min, failures: cs.failures.slice(0, 6) });
  const bad = touch.filter(x => !x.pass);
  const badBottom = touchBottom.filter(x => !x.pass);
  check(prefix + ' · 顶部与回到底部、复制/重试等主控件触控目标均 ≥44px', bad.length === 0 && badBottom.length === 0 && touch.length >= 4 && touch.some(x => x.id === 'btnNew') && touch.some(x => x.id === 'toBottom') && touchBottom.some(x => /^复制/.test(x.text)), { topButtons: touch.map(x => ({ id: x.id, cls: x.cls, text: x.text, w: x.rect.width, h: x.rect.height })), bottomButtons: touchBottom.map(x => ({ id: x.id, cls: x.cls, text: x.text, w: x.rect.width, h: x.rect.height })), bad, badBottom });
  // 真实观感复核：按钮落在 .composer.has-jump 单独预留的 48px 带里（log 的 overflow 裁剪线之上不可见）。
  // 未裁剪的 .msg/table/tr DOMRect 会延伸到按钮下方，因此必须区分 raw rect 与裁剪后的可见区，并用 elementsFromPoint 二次核验。
  const underPaint = jump.underContent || [];
  const underContentHits = underPaint.filter(s => /(\.msg|\.bubble|table|td\b|tr\b|rankStamp|cellValue|cellLabel)/.test(s));
  const jumpOk = jump.present && jump.button.top >= jump.log.bottom - 0.5 && jump.button.bottom <= jump.dock.top + 0.5 && !jump.buttonDock.hit && jump.buttonToDockGap >= 2 && !jump.anyVisibleIntersection && !(jump.cellValueEls || []).length && underContentHits.length === 0 && jump.stamps.every(s => !s.visibleIntersectsButton);
  check(prefix + ' · 回到底部按钮位于输入坞预留带、与输入坞留出呼吸间距，不遮任何可见账行文字/数值/评级章', jumpOk, { button: jump.button, logBottom: jump.log.bottom, composerTop: jump.composer.top, dockTop: jump.dock.top, buttonTopClearanceBelowLog: +(jump.button.top - jump.log.bottom).toFixed(2), buttonDockGap: jump.buttonToDockGap, rawRectOnly: { lastRowBottom: jump.lastRow.rect.bottom, botMsgBottom: jump.msgs.find(x => x.who === 'bot').rect.bottom, tableBottom: jump.tables[0].rect.bottom, note: 'raw DOM rect 延伸到 composer；被 #log overflow 裁剪，不可见' }, clippedVisible: { lastRowBottom: jump.lastRow.clipped.bottom, botMsgBottom: jump.msgs.find(x => x.who === 'bot').clipped.bottom, tableBottom: jump.tables[0].clipped.bottom }, cellsRawVsButton: jump.cells.map(c => ({ col: c.col, rect: c.rect, intersectsButton: c.intersectsButton, visibleIntersectsButton: c.visibleIntersectsButton })), stampsRawIntersect: jump.stamps.filter(s => s.intersectsButton), visibleIntersections: jump.anyVisibleIntersection, cellValueHits: jump.cellValueEls, elementsFromPointUnderButton: jump.underContent, sampleCount: jump.sampleCount });
  check(prefix + ' · 可回滚时日志下缘 22px 渐隐，滑到底后渐隐与按钮同时撤除', jump.canJump === true && /linear-gradient/.test(jump.maskImage) && /rgba\(0, 0, 0, 0\)/.test(jump.maskImage) && bottomState.atBottom && bottomState.canJump === false && (bottomState.maskImage === 'none' || bottomState.maskImage === ''), { canJump: jump.canJump, maskImage: jump.maskImage, bottomState });
  await closePage(h);
  return { metrics: m, contrast: tc, textContrast: cs, touch, jumpAudit: jump, bottomState, screenshot: s };
}

async function testMobilePartial() {
  mode = 'normal';
  const h = await openPage({ w: 390, h: 844, theme: 'light', label: 'mobile-partial-light' });
  const p = h.page;
  await send(p, '部分失败原因链检查');
  await waitFinished(p);
  await scrollTo(p, '.msg.bot .tool.fail', 76);
  await sleep(120);
  const toolsShot = await shot(p, 'design-mobile-390-partial-tools-light.png');
  await scrollTo(p, '.msg.bot .err', 160);
  await sleep(120);
  const m = await p.evaluate(() => {
    const rect = el => { const r = el.getBoundingClientRect(); return { left: +r.left.toFixed(2), top: +r.top.toFixed(2), right: +r.right.toFixed(2), bottom: +r.bottom.toFixed(2), width: +r.width.toFixed(2), height: +r.height.toFixed(2) }; };
    const log = document.querySelector('#log'), lr = log.getBoundingClientRect();
    const q = s => document.querySelector('.msg.bot ' + s);
    return {
      docSW: document.documentElement.scrollWidth, viewportW: innerWidth, log: rect(log), scrollTop: log.scrollTop,
      err: q('.err') ? { text: q('.err').innerText.trim(), rect: rect(q('.err')), scrollWidth: q('.err').scrollWidth, clientWidth: q('.err').clientWidth } : null,
      retry: q('.retry') ? { text: q('.retry').innerText.trim(), rect: rect(q('.retry')), display: getComputedStyle(q('.retry')).display } : null,
      retryWhole: q('.retryWhole') ? { text: q('.retryWhole').innerText.trim(), rect: rect(q('.retryWhole')) } : null,
      toolFail: q('.tool.fail') ? { text: q('.tool.fail').innerText.trim(), rect: rect(q('.tool.fail')) } : null,
      reason: q('.toolReason') ? { text: q('.toolReason').innerText.trim(), rect: rect(q('.toolReason')), scrollWidth: q('.toolReason').scrollWidth, clientWidth: q('.toolReason').clientWidth } : null,
      finishHint: q('.finishHint') ? { text: q('.finishHint').innerText.trim(), rect: rect(q('.finishHint')), cls: q('.finishHint').className } : null,
      table: q('table.md') ? { rect: rect(q('table.md')), scrollWidth: q('table.md').scrollWidth, clientWidth: q('table.md').clientWidth } : null,
      tools: [...document.querySelectorAll('.msg.bot .tool')].map(e => ({ text: e.innerText.trim(), cls: e.className, rect: rect(e), before: getComputedStyle(e, '::before').content, beforeDisplay: getComputedStyle(e, '::before').display, icon: e.querySelector('.toolIco') ? { w: rect(e.querySelector('.toolIco')).width, h: rect(e.querySelector('.toolIco')).height, stroke: getComputedStyle(e.querySelector('.toolIco')).stroke, pathCount: e.querySelectorAll('.toolIco path').length, first: e.querySelector('.toolIco').firstElementChild ? true : false } : null })),
      reasonStyle: q('.toolReason') ? (() => { const e = q('.toolReason'), cs = getComputedStyle(e), pb = getComputedStyle(e, '::before'); return { borderTopWidth: cs.borderTopWidth, borderLeftWidth: cs.borderLeftWidth, borderTopStyle: cs.borderTopStyle, borderTopColor: cs.borderTopColor, borderRadius: cs.borderRadius, backgroundColor: cs.backgroundColor, beforeContent: pb.content, beforeWidth: pb.width, beforeHeight: pb.height, beforeRadius: pb.borderRadius, beforeBg: pb.backgroundColor }; })() : null,
      meta: q('.meta') ? (() => { const e = q('.meta'), mr = rect(e), kids = [...e.children].map(k => ({ cls: k.className, tag: k.tagName, text: k.innerText.replace(/\s+/g, ' ').trim().slice(0, 30), rect: rect(k) })), actions = e.querySelector('.metaActions'), acs = actions ? getComputedStyle(actions) : null, acts = actions ? [...actions.children].map(k => ({ tag: k.tagName, text: k.innerText.trim(), rect: rect(k) })) : []; return { rect: mr, display: getComputedStyle(e).display, flexWrap: getComputedStyle(e).flexWrap, children: kids, actions: actions ? { rect: rect(actions), display: acs.display, gap: acs.gap, marginLeft: acs.marginLeft, js: acts.length } : null, buttons: acts }; })() : null
    };
  });
  const cs = contrastSummary(await auditAllText(p));
  const touch = await auditTouch(p);
  const s = await shot(p, 'design-mobile-390-partial-error-light.png');
  const prefix = '手机 390×844 部分失败';
  const retry = m.retryWhole || m.retry;
  const retryInView = retry && retry.rect.left >= 0 && retry.rect.right <= 390 && retry.rect.top >= m.log.top && retry.rect.bottom <= 844 && retry.rect.height >= 44 && retry.rect.width >= 44;
  check(prefix + ' · 工具失败原因链保留且文案完整不截断', !!m.toolFail && /B 站搜索暂时不可用/.test(m.reason?.text || '') && m.reason.scrollWidth <= m.reason.clientWidth + 1 && m.reason.rect.right <= m.log.right + 0.75 && /3|部分|失败/.test(m.finishHint?.text || ''), { toolFail: m.toolFail, reason: m.reason, finishHint: m.finishHint, tools: m.tools });
  check(prefix + ' · 失败原因可见，重试按钮“重试这条”在视口内且 ≥44px', !!m.toolFail && !!m.reason && retryInView && /重试/.test(retry.text) && m.reason.scrollWidth <= m.reason.clientWidth + 1 && m.reason.rect.right <= m.log.right + 0.75, { err: m.err, retry: m.retry, retryWhole: m.retryWhole, reason: m.reason, toolFail: m.toolFail });
  const iconsOk = m.tools.length === 3 && m.tools.filter(t => /\bok\b/.test(t.cls)).length === 2 && m.tools.filter(t => /\bfail\b/.test(t.cls)).length === 1 && m.tools.every(t => t.icon && t.icon.w === 14 && t.icon.h === 14 && t.icon.pathCount >= 1 && t.icon.stroke !== 'none' && (t.before === 'none' || t.beforeDisplay === 'none'));
  check(prefix + ' · 成功/失败工具态用内联 SVG 勾叉替代 Unicode/伪元素，颜色语义保留', iconsOk, m.tools);
  const rs = m.reasonStyle;
  const reasonOk = !!rs && rs.borderTopWidth === '1px' && rs.borderLeftWidth === '1px' && rs.borderTopStyle === 'solid' && rs.borderRadius === '10px' && rs.backgroundColor !== 'rgba(0, 0, 0, 0)' && rs.beforeContent !== 'none' && rs.beforeWidth === '6px' && rs.beforeHeight === '6px' && /^(50%|3px)$/.test(rs.beforeRadius);
  check(prefix + ' · 失败原因改为全边框浅红提示条 + 圆点，取消左侧单边色条', reasonOk, rs);
  const mt = m.meta, ma = mt && mt.actions;
  const infoKids = mt ? mt.children.filter(k => !/metaActions/.test(String(k.cls))) : [];
  const infoBottom = infoKids.length ? Math.max(...infoKids.map(k => k.rect.bottom)) : null;
  const acts = mt ? mt.buttons : [];
  const sameRow = acts.length === 2 && Math.abs((acts[0].rect.top + acts[0].rect.bottom) / 2 - (acts[1].rect.top + acts[1].rect.bottom) / 2) <= 1.5;
  const metaGroupOk = !!ma && (ma.display === 'inline-flex' || ma.display === 'flex') && ma.gap === '0px' && parseFloat(ma.marginLeft) > 0 && mt.children[mt.children.length - 1].cls === 'metaActions' && acts.length === 2 && /重试/.test(acts[0].text) && acts[1].text === '复制' && sameRow && infoBottom <= ma.rect.top + 1 && mt.rect.right <= m.log.right + 0.75 && ma.rect.right <= mt.rect.right + 0.75;
  check(prefix + ' · 手机底栏拆成信息行 + 动作组：「重试这条」与「复制」同排右对齐，不再让复制单独掉行', metaGroupOk, { meta: mt, infoBottom, sameRow });
  check(prefix + ' · 无横向溢出，错误态对比度与触控目标达标', m.docSW <= 390 && cs.failures.length === 0 && touch.every(x => x.pass), { docSW: m.docSW, textMin: cs.min, textFailures: cs.failures.slice(0, 6), touchBad: touch.filter(x => !x.pass) });
  await closePage(h);
  return { metrics: m, textContrast: cs, touch, screenshots: [toolsShot, s] };
}

async function testMobileRestored() {
  mode = 'scores';
  const h = await openPage({ w: 390, h: 844, theme: 'light', label: 'mobile-restored-light' });
  const p = h.page;
  await send(p, '手机刷新恢复检查');
  await waitFinished(p);
  const before = await p.evaluate(() => ({ msgs: document.querySelectorAll('#messages .msg').length, stored: !!sessionStorage.getItem('miruku.conversation'), rows: document.querySelectorAll('.bubble table.md tbody tr').length }));
  await p.reload({ waitUntil: 'domcontentloaded' });
  await p.waitForFunction(() => { const input = document.querySelector('#input'); return input && !input.disabled && document.querySelectorAll('#messages .msg').length >= 2 && document.querySelector('.msg.bot .finishHint'); }, { timeout: 8000 });
  await sleep(220);
  await scrollTo(p, '.bubble table.md', 6);
  await sleep(120);
  const after = await tableMobileMetrics(p);
  const restored = await p.evaluate(() => ({ msgs: document.querySelectorAll('#messages .msg').length, restoredMsgs: document.querySelectorAll('#messages .msg.restored').length, userText: document.querySelector('.msg.user .bubble')?.innerText.trim() || '', botStampCount: document.querySelectorAll('.msg.bot .rankStamp').length, hasConversationClass: document.body.classList.contains('has-conversation'), footerVisible: getComputedStyle(document.querySelector('.foot')).display !== 'none' }));
  const cs = contrastSummary(await auditAllText(p));
  await p.evaluate(() => { const log = document.querySelector('#log'); log.scrollTop = log.scrollHeight; });
  await sleep(100);
  const s = await shot(p, 'design-mobile-390-restored-light.png');
  const prefix = '手机 390×844 刷新恢复';
  check(prefix + ' · 真实发送→刷新后消息/表/评级章全部恢复', before.msgs === 2 && before.stored && before.rows === 5 && after.rows.length === 5 && restored.msgs === 2 && restored.userText === '手机刷新恢复检查' && restored.botStampCount === 5 && restored.hasConversationClass, { before, restored, rows: after.rows.length });
  check(prefix + ' · 恢复后成绩卡仍为 grid 且无横向溢出', after.rows.every(r => r.display === 'grid' && r.layoutOk) && after.docSW <= 390 && !after.overflow, { displays: after.rows.map(r => r.display), docSW: after.docSW, overflow: after.overflow });
  check(prefix + ' · 恢复态文字对比度达标', cs.failures.length === 0, { textMin: cs.min, failures: cs.failures.slice(0, 6) });
  await closePage(h);
  return { before, restored, metrics: after, textContrast: cs, screenshot: s };
}

async function testMobileSettings(theme) {
  const h = await openPage({ w: 390, h: 844, theme, label: 'mobile-settings-' + theme });
  const p = h.page;
  await p.click('#btnSettings');
  await p.waitForFunction(() => { const s = document.querySelector('#settings'); return s && !s.hidden; }, { timeout: 3000 });
  await sleep(240);
  const m = await p.evaluate(() => {
    const rect = el => { const r = el.getBoundingClientRect(); return { left: +r.left.toFixed(2), top: +r.top.toFixed(2), right: +r.right.toFixed(2), bottom: +r.bottom.toFixed(2), width: +r.width.toFixed(2), height: +r.height.toFixed(2) }; };
    const s = document.querySelector('#settings'), sc = getComputedStyle(s);
    const close = document.querySelector('#btnCloseSettings'), input = document.querySelector('#tokenInput'), mock = document.querySelector('.check'), note = document.querySelector('.settings .note'), toggle = document.querySelector('#mockToggle'), tcs = getComputedStyle(toggle), knob = getComputedStyle(toggle, '::after'), tr = rect(toggle);
    return {
      visible: !s.hidden && getComputedStyle(s).display !== 'none', rect: rect(s), radius: sc.borderRadius, bg: sc.backgroundColor, overflowY: sc.overflowY, scrollHeight: s.scrollHeight, clientHeight: s.clientHeight, scrollWidth: s.scrollWidth, clientWidth: s.clientWidth,
      close: { text: close.innerText.trim(), rect: rect(close) }, input: { rect: rect(input), placeholder: input.getAttribute('placeholder') }, check: { rect: rect(mock), text: mock.innerText.replace(/\s+/g, ' ').trim() }, note: { rect: rect(note), text: note.innerText.slice(0, 80) },
      focusId: document.activeElement.id, role: s.getAttribute('role'), ariaModal: s.getAttribute('aria-modal'), docSW: document.documentElement.scrollWidth,
      toggle: { rect: tr, checked: toggle.checked, borderWidth: tcs.borderTopWidth, borderColor: tcs.borderTopColor, bg: tcs.backgroundColor, knobShadow: knob.boxShadow, knobBg: knob.backgroundColor, knobW: knob.width, knobH: knob.height }
    };
  });
  const cs = contrastSummary(await auditAllText(p));
  const touch = await auditTouch(p);
  const s = await shot(p, 'design-mobile-390-settings-' + theme + '.png');
  const prefix = '手机 390×844 设置 ' + (theme === 'light' ? '亮' : '暗');
  const within = m.rect.left >= 0 && m.rect.top >= 0 && m.rect.right <= 390.5 && m.rect.bottom <= 844.5;
  check(prefix + ' · 纸卡设置面板在视口内、圆角 24/不横溢', m.visible && within && m.radius === '24px' && m.bg === (theme === 'light' ? 'rgb(251, 250, 245)' : 'rgb(16, 35, 63)') && m.scrollWidth <= m.clientWidth + 1 && m.docSW <= 390 && m.role === 'dialog' && m.ariaModal === 'true', { rect: m.rect, radius: m.radius, bg: m.bg, scrollHeight: m.scrollHeight, clientHeight: m.clientHeight, overflowY: m.overflowY, docSW: m.docSW, role: m.role });
  check(prefix + ' · 关闭/口令字段/Mock 开关在面板内且可见', m.close.rect.width >= 44 && m.close.rect.height >= 44 && m.close.rect.top >= m.rect.top && m.close.rect.right <= m.rect.right && m.input.rect.top >= m.rect.top && m.input.rect.right <= m.rect.right + 0.5 && m.input.rect.top <= 844 && m.check.rect.top >= 0 && m.check.rect.top <= 844, { close: m.close, input: m.input, check: m.check });
  const rgb = s => (s.match(/[\d.]+/g) || []).slice(0, 3).map(Number);
  const lum = c => { const f = v => { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const ratio = (a, b) => { const x = lum(rgb(a)), y = lum(rgb(b)); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const tg = m.toggle, trackCr = +ratio(tg.borderColor, m.bg).toFixed(2);
  const toggleOk = tg.checked === false && tg.rect.width === 44 && tg.rect.height === 26 && parseFloat(tg.borderWidth) >= 1 && parseFloat(tg.borderWidth) <= 1.5 && tg.borderColor === (theme === 'light' ? 'rgb(86, 101, 122)' : 'rgb(155, 172, 196)') && trackCr >= 3 && tg.knobShadow !== 'none' && /rgb/.test(tg.knobShadow) && tg.knobBg === m.bg && tg.knobW === '18px' && tg.knobH === '18px';
  check(prefix + ' · 未选中的 Mock 开关清晰可辨：44×26 轨道、≥1px 深阶边线对纸卡 ≥3:1、白钮带 1px 描环', toggleOk, { ...tg, trackContrast: trackCr });
  check(prefix + ' · 面板文字/占位符对比度 ≥4.5:1 且全部触控 ≥44px', cs.failures.length === 0 && touch.every(x => x.pass), { textMin: cs.min, failures: cs.failures.slice(0, 8), touchBad: touch.filter(x => !x.pass), touchCount: touch.length });
  await closePage(h);
  return { metrics: m, contrast: cs, touch, screenshot: s };
}

async function testTablet(w, hgt) {
  mode = 'scores';
  const h = await openPage({ w, h: hgt, theme: 'light', label: 'tablet-' + w + '-scores-light' });
  const p = h.page;
  await send(p, '平板抽样 ' + w);
  await waitFinished(p);
  await scrollTo(p, '.bubble table.md', 8);
  const g = await layoutGeneral(p);
  const t = await tableDesktopMetrics(p);
  const cs = contrastSummary(await auditAllText(p));
  const s = await shot(p, 'design-tablet-' + w + '-scores-light.png');
  const prefix = '平板 ' + w + '×' + hgt;
  const tabletSettings = await p.evaluate(() => {
    const s = document.querySelector('#selRegion');
    const before = { toggle: document.querySelector('#mockToggle')?.checked === false, region: s?.value || '', regionInSettings: !!document.querySelector('#settings #selRegion') };
    s.value = 'jp'; s.dispatchEvent(new Event('change', { bubbles: true }));
    const changed = { fact: document.querySelector('#factRegion')?.textContent.trim(), stored: localStorage.getItem('miruku.region'), selected: s.value };
    s.value = 'cn'; s.dispatchEvent(new Event('change', { bubbles: true }));
    const restored = { fact: document.querySelector('#factRegion')?.textContent.trim(), stored: localStorage.getItem('miruku.region'), selected: s.value };
    return { ...before, changed, restored };
  });
  const tabletFacts = g.facts.length === 5 && g.facts.every(f => f.bg === 'rgba(0, 0, 0, 0)' && f.border === '0px' && f.shadow === 'none' && f.decoration === 0) && g.facts.map(f => f.label).join('|') === '服务|模型|数据|版本|地区';
  check(prefix + ' · 五项事实无装饰恢复（单行完整），设置地区与左栏联动，旧状态卡不回流', tabletFacts && g.oldStatusNodes === 0 && tabletSettings.toggle === true && tabletSettings.region === 'cn' && tabletSettings.regionInSettings === true && tabletSettings.changed.fact === '日服' && tabletSettings.changed.stored === 'jp' && tabletSettings.changed.selected === 'jp' && tabletSettings.restored.fact === '国服' && tabletSettings.restored.stored === 'cn', { facts: g.facts, settings: tabletSettings });
  check(prefix + ' · 首页/对话无横向溢出且表格落在纸页内', g.docSW <= w && !g.overflow && !t.overflow && t.table.left >= g.log.rect.left - 0.75 && t.table.right <= g.log.rect.right + 0.75, { docSW: g.docSW, main: g.main, mainRadius: g.mainRadius, log: g.log, table: t.table, overflow: t.overflow, cellOverflow: t.cellOverflow });
  check(prefix + ' · 文字对比度与主控件触控目标达标', cs.failures.length === 0 && (await auditTouch(p)).every(x => x.pass), { textMin: cs.min, failures: cs.failures.slice(0, 6), touchBad: (await auditTouch(p)).filter(x => !x.pass) });
  await closePage(h);
  return { general: g, table: t, textContrast: cs, screenshot: s };
}

async function testReducedMotion() {
  mode = 'motion';
  const h = await openPage({ w: 1440, h: 900, theme: 'light', reduced: true, label: 'reduced-motion' });
  const p = h.page;
  await send(p, '减少动效状态检查');
  await p.waitForFunction(() => document.querySelector('.msg.bot .tool.run') && document.querySelector('.msg.bot .bubble.typing'), { timeout: 5000 });
  await sleep(120);
  const first = await p.evaluate(() => {
    const rect = el => { const r = el.getBoundingClientRect(); return { left: +r.left.toFixed(2), top: +r.top.toFixed(2), right: +r.right.toFixed(2), bottom: +r.bottom.toFixed(2), width: +r.width.toFixed(2), height: +r.height.toFixed(2) }; };
    const run = document.querySelector('.msg.bot .tool.run'), pseudo = getComputedStyle(run, '::before'), dot = document.querySelector('.msg.bot .bubble.typing .dots i'), dcs = getComputedStyle(dot), msg = document.querySelector('.msg.bot'), mcs = getComputedStyle(msg);
    const sug = getComputedStyle(document.querySelector('#suggestions button'));
    const vars = { reduce: matchMedia('(prefers-reduced-motion: reduce)').matches };
    return {
      matches: matchMedia('(prefers-reduced-motion: reduce)').matches,
      msgAnimation: mcs.animationName, msgDuration: mcs.animationDuration,
      toolText: run.innerText.trim(), toolOpacity: pseudo.opacity, toolAnimation: pseudo.animationName, toolDuration: pseudo.animationDuration, toolTransform: pseudo.transform, toolBorder: pseudo.borderTopWidth + ' ' + pseudo.borderTopStyle + ' ' + pseudo.borderTopColor,
      dotOpacity: dcs.opacity, dotAnimation: dcs.animationName, dotDuration: dcs.animationDuration, dotTransform: dcs.transform, dots: [...document.querySelectorAll('.msg.bot .bubble.typing .dots i')].map(rect),
      typing: document.querySelector('.msg.bot .bubble.typing')?.className || '', typingText: document.querySelector('.msg.bot .bubble.typing')?.innerText.trim() || '',
      suggestTransition: sug.transitionDuration, sendTransition: getComputedStyle(document.querySelector('#send')).transitionDuration
    };
  });
  const s = await shot(p, 'design-desktop-1440-reduced-motion.png');
  await closePage(h, true);
  check('减少动效 · 提示与打字点静止但状态可见', first.matches === true && first.msgAnimation === 'none' && first.toolAnimation === 'none' && first.dotAnimation === 'none' && parseFloat(first.toolOpacity) >= 0.99 && parseFloat(first.dotOpacity) >= 0.99 && first.toolTransform === 'none' && first.dotTransform === 'none' && first.dots.length === 3 && /进行中|搜索中|检索中/.test(first.toolText) && first.typingText !== undefined, first);
  const dur = v => Math.max(...String(v).split(',').map(x => x.trim()).map(x => x.endsWith('ms') ? parseFloat(x) / 1000 : parseFloat(x)));
  check('减少动效 · 过渡时长压缩到近零', dur(first.suggestTransition) <= 0.002 && dur(first.sendTransition) <= 0.002, { suggestTransition: first.suggestTransition, sendTransition: first.sendTransition });
  // Control page: without reduce, the same state really does animate, proving the media query is what stops it.
  mode = 'motion';
  const c = await openPage({ w: 1440, h: 900, theme: 'light', reduced: false, label: 'motion-control' });
  await send(c.page, '普通动效对照');
  await c.page.waitForFunction(() => document.querySelector('.msg.bot .tool.run') && document.querySelector('.msg.bot .bubble.typing'), { timeout: 5000 });
  const normal = await c.page.evaluate(() => ({ matches: matchMedia('(prefers-reduced-motion: reduce)').matches, toolAnimation: getComputedStyle(document.querySelector('.msg.bot .tool.run'), '::before').animationName, dotAnimation: getComputedStyle(document.querySelector('.msg.bot .typing .dots i')).animationName, msgAnimation: getComputedStyle(document.querySelector('.msg.bot')).animationName }));
  await closePage(c, true);
  check('减少动效 · 对照组确认普通模式确有动效（非环境误判）', normal.matches === false && normal.toolAnimation === 'breathe' && normal.dotAnimation === 'barPulse' && normal.msgAnimation === 'msgIn', normal);
  return { reduced: first, control: normal, screenshot: s };
}

async function main() {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  base = 'http://127.0.0.1:' + server.address().port + '/';
  browser = await puppeteer.launch({ executablePath: EDGE, headless: true, args: ['--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage', '--force-device-scale-factor=1'] });
  report.browser = await browser.version();
  report.node = process.version;
  report.edgeExecutable = EDGE;
  report.targetHashBefore = crypto.createHash('sha256').update(fs.readFileSync(TARGET)).digest('hex');
  console.log('Browser: ' + report.browser);
  console.log('Target SHA-256: ' + report.targetHashBefore);
  console.log('Output: ' + OUT);

  await testDesktopHome('light');
  await testDesktopHome('dark');
  await testDesktopScores('light');
  await testDesktopScores('dark');
  await testBoundary('light');
  await testBoundary('dark');
  await testDesktopMixed('light');
  await testDesktopMixed('dark');
  await testLong(1440, 900, 'light', 'desktop-long-light');
  await testMobileHome('light');
  await testMobileHome('dark');
  await testMobileScores();
  await testMobilePartial();
  await testMobileRestored();
  await testMobileSettings('light');
  await testMobileSettings('dark');
  await testTablet(820, 1000);
  await testTablet(1024, 900);
  await testLong(390, 844, 'light', 'mobile-long-light');
  await testReducedMotion();

  const origin = new URL(base).origin;
  const external = report.requests.filter(r => !r.url.startsWith(origin) && !r.url.startsWith('data:') && !r.url.startsWith('blob:'));
  const resourceTypes = [...new Set(report.requests.map(r => r.type))].sort();
  check('零外部资源请求 · 全部请求指向本地 mock 源或 data/blob', external.length === 0 && report.requests.length > 0, { totalRequests: report.requests.length, external, resourceTypes, origins: [...new Set(report.requests.map(r => { try { return new URL(r.url).origin; } catch (_) { return 'inline'; } }))] });
  const pageErrors = report.pageLogs.flatMap(l => l.pageErrors.map(e => ({ page: l.label, error: e })));
  const consoleErrors = report.pageLogs.flatMap(l => l.consoleErrors.map(e => ({ page: l.label, error: e })));
  const failed = report.pageLogs.flatMap(l => l.requestFailures.map(e => ({ page: l.label, error: e })));
  check('JS 异常/未预期控制台错误/失败请求为零', pageErrors.length === 0 && consoleErrors.length === 0 && failed.length === 0, { pageErrors, consoleErrors, failed });
  report.targetHashAfter = crypto.createHash('sha256').update(fs.readFileSync(TARGET)).digest('hex');
  check('验证过程未改动产品源码（SHA-256 前后一致）', report.targetHashBefore === report.targetHashAfter, { before: report.targetHashBefore, after: report.targetHashAfter });
}

main().catch(async e => {
  console.error('FATAL', e && e.stack || e);
  report.fatal = String(e && e.stack || e);
}).finally(async () => {
  try { await browser?.close(); } catch (_) {}
  for (const res of activeHolds) { try { res.destroy(); } catch (_) {} }
  try { server.closeAllConnections?.(); } catch (_) {}
  await new Promise(resolve => server.close(resolve));
  const passed = report.tests.filter(t => t.pass).length;
  const failed = report.tests.filter(t => !t.pass).length;
  report.summary = { total: report.tests.length, passed, failed, screenshots: report.ids.length, durationMs: Date.now() - SCRIPT_START, finishedAt: new Date().toISOString() };
  fs.writeFileSync(path.join(OUT, 'design-visual-report.json'), JSON.stringify(report, null, 2));
  console.log('RESULT ' + passed + '/' + (passed + failed) + ' passed · ' + report.ids.length + ' screenshots · ' + (report.summary.durationMs / 1000).toFixed(1) + 's');
  if (failed || report.fatal) process.exitCode = 1;
});
