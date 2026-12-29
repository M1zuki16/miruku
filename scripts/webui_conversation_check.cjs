'use strict';
// Isolated browser QA for Miruku's conversation persistence. Serves the real page from disk,
// mocks only the HTTP/SSE transport, and writes evidence to MIRUKU_QA_OUT (default: OS temp).
// Needs `puppeteer-core` resolvable through NODE_PATH and a Chromium browser at CHROME_PATH.
const http = require('http');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const os = require('os');
const puppeteer = require('puppeteer-core');

const ROOT = path.resolve(__dirname, '..');
const TARGET = path.join(ROOT, 'miruku', 'api', 'static', 'index.html');
const OUT = process.env.MIRUKU_QA_OUT || path.join(os.tmpdir(), 'miruku-conversation-qa-report');
fs.mkdirSync(OUT, { recursive: true });
const EDGE = process.env.CHROME_PATH || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const hashFile = () => crypto.createHash('sha256').update(fs.readFileSync(TARGET)).digest('hex');
const initialHash = hashFile();
const sleep = ms => new Promise(r => setTimeout(r, ms));
const results = [];
const evidence = { startedAt: new Date().toISOString(), target: TARGET, targetHashBefore: initialHash, browser: {}, server: { streams: [], resets: [], pageReads: [] }, tests: results };
function record(name, ok, detail) {
  results.push({ name, ok: !!ok, detail });
  console.log((ok ? 'PASS ' : 'FAIL ') + name + (detail === undefined ? '' : ' — ' + (typeof detail === 'string' ? detail : JSON.stringify(detail))));
}
function check(name, condition, detail) { record(name, condition, condition ? detail : detail); return !!condition; }
function equal(name, actual, expected) { return check(name, JSON.stringify(actual) === JSON.stringify(expected), { actual, expected }); }

const ANSWER = [
  '## 先看结论',
  '',
  '单曲 Rating 是 **296**。它只由定数、达成率和评价系数决定。',
  '',
  '| 曲目 | 难度 | 定数 | 达成率 | 单曲 Rating |',
  '| --- | --- | --- | --- | --- |',
  '| 示例曲 A | MASTER | 13.7 | 100.3% | 296 |',
  '| 示例曲 B | EXPERT | 12.8 | 102.5% | 280 |',
  '| 示例曲 C | MASTER | 14.2 | 99.5% | 294 |',
  '',
  '### 怎么验算',
  '',
  '把每一步摊开：',
  '',
  '- 代入公式',
  '- 向下取整',
  '',
  '```text',
  '13.7 × 1.003 × 21.6 = 296.80 → 296',
  '```',
  ''
].join('\n');
const MAIMAI_EDGE_ANSWER = [
  '## 难度与评级边界样例',
  '',
  '| 样例 | 难度 | 达成率 |',
  '| --- | --- | --- |',
  '| 绿谱下界 | BASIC | 50.0% |',
  '| 绿谱 B | BASIC | 60.0% |',
  '| 黄谱 BB | ADVANCED | 70.0% |',
  '| 黄谱 BBB | ADVANCED | 75.0% |',
  '| 红谱 A | EXPERT | 80.0% |',
  '| 红谱 AA | EXPERT | 90.0% |',
  '| 紫谱 AAA | MASTER | 94.0% |',
  '| 紫谱 S | MASTER | 97.0% |',
  '| 紫谱 S+ | MASTER | 98.0% |',
  '| 紫谱 SS | MASTER | 99.0% |',
  '| 紫谱 SS+ | MASTER | 99.5% |',
  '| 紫谱 SSS | MASTER | 100.0% |',
  '| 白谱 SSS+ | Re:MASTER | 100.5% |',
  '| 封顶前一档 | MASTER | 100.499% |',
  '| 低于五成 | MASTER | 49.9% |',
  '| 超出上限 | EXPERT | 104% |',
  '',
  '| 字段说明 | 难度备注 | 达成率备注 |',
  '| --- | --- | --- |',
  '| 自由文本 MASTER 100.5% | MASTER | 100.5% |',
  '| 混合写法 | MASTER（紫） | 约 99.5% |',
  '',
  '普通正文里写 MASTER 和 100.5% 只是说明，不应该出现徽标。',
  ''
].join('\n');
const FAIL_REASON = 'B 站搜索暂时不可用（HTTP 503）。这次计算不受影响，稍后可以重新提问再试。';
let mode = 'normal';
let healthMock = false;
function sse(res, event, data) {
  if (res.destroyed || res.writableEnded) return false;
  res.write('event: ' + event + '\ndata: ' + JSON.stringify(data) + '\n\n');
  return true;
}
function hold(res, ms) {
  return new Promise(resolve => {
    let done = false;
    const finish = () => { if (done) return; done = true; clearTimeout(t); resolve(); };
    const t = setTimeout(finish, ms);
    res.once('close', finish);
    res.once('finish', finish);
  });
}
async function readBody(req) {
  let raw = '';
  for await (const chunk of req) raw += chunk;
  return raw;
}
const server = http.createServer(async (req, res) => {
  const pathname = new URL(req.url, 'http://127.0.0.1').pathname;
  try {
    if (req.method === 'GET' && pathname === '/') {
      const bytes = fs.readFileSync(TARGET);
      const digest = crypto.createHash('sha256').update(bytes).digest('hex');
      evidence.server.pageReads.push({ at: new Date().toISOString(), bytes: bytes.length, sha256: digest });
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Content-Length': bytes.length, 'Cache-Control': 'no-store' });
      res.end(bytes);
      return;
    }
    if (req.method === 'GET' && pathname === '/health') {
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({ ok: true, model: 'deepseek-flash', llm_ready: true, llm_key_present: true, llm_last_error: null, mock: healthMock, app_version: '1.0.0', songs: 1817, sheets: 7455 }));
      return;
    }
    if (req.method === 'GET' && pathname === '/version') {
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({ app_version: '1.0.0', region_version: 'QA fixture', data_version: 'qa-snapshot', data_release_date: '2026-12-04', data_snapshot: 'qa' }));
      return;
    }
    if (req.method === 'POST' && pathname === '/session/reset') {
      const body = JSON.parse((await readBody(req)) || '{}');
      evidence.server.resets.push(body);
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ ok: true }));
      return;
    }
    if (req.method === 'POST' && pathname === '/chat/stream') {
      const raw = await readBody(req);
      const body = JSON.parse(raw || '{}');
      const activeMode = mode;
      const record = { at: new Date().toISOString(), mode: activeMode, body, headers: { token: req.headers['x-api-token'] || null } };
      evidence.server.streams.push(record);
      if (activeMode === 'auth') {
        res.writeHead(401, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({ detail: '需要 X-API-Token' }));
        return;
      }
      res.writeHead(200, { 'Content-Type': 'text/event-stream; charset=utf-8', 'Cache-Control': 'no-cache, no-transform', 'Connection': 'keep-alive', 'X-Accel-Buffering': 'no' });
      res.flushHeaders();
      if (activeMode === 'code') {
        sse(res, 'message', { text: '```js\nconst answer = 42;\n```' });
        await sleep(10); sse(res, 'done', { steps: 0 }); res.end(); return;
      }
      if (activeMode === 'maimai') {
        sse(res, 'message', { text: MAIMAI_EDGE_ANSWER });
        await sleep(10); sse(res, 'done', { steps: 0 }); res.end(); return;
      }
      sse(res, 'tool_start', { name: 'search_songs' });
      await sleep(10);
      sse(res, 'tool_start', { name: 'bilibili_search' });
      await sleep(10);
      sse(res, 'tool_start', { name: 'calc_single_rating' });
      await sleep(10);
      sse(res, 'tool_end', { name: 'search_songs', ok: true });
      await sleep(10);
      sse(res, 'tool_end', { name: 'bilibili_search', ok: false, reason: FAIL_REASON, retryable: true });
      await sleep(10);
      if (activeMode === 'hold' || activeMode === 'hold-empty') {
        // Leave the calculator explicitly in-flight when the user refreshes: restoration must not
        // leave a pulsing "进行中" tool forever. (Normal mode finishes all three below.)
        if (activeMode === 'hold') sse(res, 'message', { text: '先看结论：单曲 Rating 是 **296**。' });
        await hold(res, 15000);
        if (!res.destroyed && !res.writableEnded) res.end();
        record.closedAt = new Date().toISOString();
        return;
      }
      sse(res, 'tool_end', { name: 'calc_single_rating', ok: true });
      await sleep(10);
      sse(res, 'message', { text: ANSWER });
      await sleep(12);
      sse(res, 'done', { steps: 3 });
      res.end();
      return;
    }
    res.writeHead(404, { 'Content-Type': 'text/plain' }); res.end('not found');
  } catch (e) {
    evidence.server.lastError = String(e && e.stack || e);
    if (!res.headersSent) res.writeHead(500, { 'Content-Type': 'text/plain' });
    if (!res.writableEnded) res.end('fixture error');
  }
});

let browser;
const consoleByPage = new Map();
async function openPage(label, width = 1280, height = 800, initScript = null) {
  const page = await browser.newPage();
  await page.setViewport({ width, height, deviceScaleFactor: 1 });
  const logs = { consoleErrors: [], pageErrors: [], requestFailures: [] };
  consoleByPage.set(label, logs);
  page.on('pageerror', e => logs.pageErrors.push(String(e)));
  page.on('console', msg => { if (msg.type() === 'error') logs.consoleErrors.push(msg.text()); });
  page.on('requestfailed', req => { const f = req.failure(); if (f && !/ERR_ABORTED/.test(f.errorText)) logs.requestFailures.push(req.url() + ': ' + f.errorText); });
  if (initScript) await page.evaluateOnNewDocument(initScript);
  await page.goto(evidence.base, { waitUntil: 'domcontentloaded' });
  await page.waitForFunction(() => { const i = document.querySelector('#input'); return !!(i && !i.disabled && document.querySelectorAll('#suggestions button').length === 5); }, { timeout: 8000 });
  return page;
}
async function resetPage(page) {
  mode = 'normal';
  // Clearing storage alone is not enough: the outgoing page's pagehide flush would write its
  // in-memory conversation straight back. Block its writes, then reload into a fresh document.
  await page.evaluate(() => {
    try { Storage.prototype.setItem = function(){ throw new Error('writes blocked during QA reset'); }; } catch (_) {}
    localStorage.clear(); sessionStorage.clear();
  });
  await page.reload({ waitUntil: 'domcontentloaded' });
  await page.waitForFunction(() => { const i = document.querySelector('#input'); return !!(i && !i.disabled && document.querySelectorAll('#suggestions button').length === 5); }, { timeout: 8000 });
  await page.waitForFunction(() => document.querySelectorAll('#suggestions button').length === 5, { timeout: 5000 });
}
async function typeAndSend(page, text) {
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
}
// R-01: waitFinished only proves the text is in the DOM; it can still be mid `msgIn`
// (opacity/translate) or mid colour transition when the next line paints a screenshot.
// Wait on real animation/computed-style state rather than a guessed sleep, so reduced-motion
// (where animations are disabled) settles immediately and never becomes a timing race.
async function waitEntrySettled(page, timeout = 3000) {
  const handle = await page.waitForFunction(() => {
    const msgs = [...document.querySelectorAll('#messages .msg')];
    if (!msgs.length) return false;
    const isIdentity = t => !t || t === 'none' ||
      t === 'matrix(1, 0, 0, 1, 0, 0)' ||
      t === 'matrix3d(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)';
    const describe = m => {
      const s = getComputedStyle(m);
      const anims = m.getAnimations({ subtree: true }).map(a => ({
        state: a.playState,
        name: a.animationName || a.transitionProperty || '',
        pending: !!a.pending
      }));
      return {
        cls: m.className, opacity: s.opacity, transform: s.transform, anims,
        settled: s.opacity === '1' && isIdentity(s.transform) &&
          anims.every(a => !a.pending && (a.state === 'finished' || a.state === 'idle'))
      };
    };
    const rows = msgs.map(describe);
    const code = document.querySelector('#messages .msg.bot:last-child .code:not(.calc)');
    const codeBg = code ? getComputedStyle(code).backgroundColor : null;
    const codeInk = code ? getComputedStyle(code.querySelector('pre')).color : null;
    const settled = rows.every(r => r.settled) && (!code || codeBg === 'rgb(10, 31, 61)');
    return settled ? { settled: true, msgs: rows, codeBg, codeInk, at: performance.now() } : false;
  }, { timeout, polling: 'raf' });
  const state = await handle.jsonValue();
  // Let the compositor present the settled frame before the caller captures it.
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
  return state;
}
async function stored(page) {
  return page.evaluate(() => { try { return JSON.parse(sessionStorage.getItem('miruku.conversation') || 'null'); } catch (_) { return 'BAD_JSON'; } });
}
function ratio(rgb1, rgb2) {
  const lin = c => { c /= 255; return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); };
  const L = rgb => 0.2126 * lin(rgb[0]) + 0.7152 * lin(rgb[1]) + 0.0722 * lin(rgb[2]);
  const p = s => (s.match(/[\d.]+/g) || []).slice(0, 3).map(Number);
  const a = L(p(rgb1)), b = L(p(rgb2)); return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}

(async () => {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  evidence.base = 'http://127.0.0.1:' + server.address().port + '/';
  browser = await puppeteer.launch({ executablePath: EDGE, headless: true, args: ['--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage', '--force-device-scale-factor=1'] });
  evidence.browser = await browser.version();
  const page = await openPage('main');
  try {
    // 1. Examples fill an editable draft; they never send silently.
    await resetPage(page);
    const beforeRequests = evidence.server.streams.length;
    const suggestionSnapshot = await page.evaluate(() => {
      const items = [...document.querySelectorAll('#suggestions button')];
      return {
        count: items.length,
        questions: items.map(b => b.dataset.q),
        visibleExamples: items.map(b => b.querySelector('.desc')?.innerText.trim() || ''),
        examplePanelText: [...document.querySelectorAll('#suggestions .desc')].map(e => e.innerText.trim()).join(' | ')
      };
    });
    check('01 五条示例存在', suggestionSnapshot.count === 5, suggestionSnapshot.count);
    check('01 示例参数在首屏可见', /14000/.test(suggestionSnapshot.examplePanelText) && /15000/.test(suggestionSnapshot.examplePanelText) && /13\.7/.test(suggestionSnapshot.examplePanelText), suggestionSnapshot.examplePanelText);
    let allDrafts = true;
    for (let i = 0; i < 5; i++) {
      await page.evaluate(n => document.querySelectorAll('#suggestions button')[n].click(), i);
      await sleep(220);
      const d = await page.evaluate(() => ({ value: document.querySelector('#input').value, count: document.querySelectorAll('#messages .msg').length, active: document.activeElement === document.querySelector('#input'), atEnd: document.querySelector('#input').selectionStart === document.querySelector('#input').value.length, welcomeHidden: document.querySelector('#welcome').hidden, stored: localStorage.getItem('miruku.draft') }));
      if (d.value !== suggestionSnapshot.questions[i] || d.count !== 0 || !d.active || !d.atEnd || d.welcomeHidden || d.stored !== d.value) { allDrafts = false; record('示例 ' + (i + 1) + ' 草稿异常', false, d); }
    }
    await sleep(250);
    check('01 五个入口只填可编辑草稿、不发送', allDrafts && evidence.server.streams.length === beforeRequests, { streamsBefore: beforeRequests, streamsAfter: evidence.server.streams.length });
    await page.evaluate(() => { const i = document.querySelector('#input'); i.value += '（我改过）'; i.dispatchEvent(new Event('input', { bubbles: true })); });
    await sleep(220);
    const editable = await page.evaluate(() => ({ val: document.querySelector('#input').value, stored: localStorage.getItem('miruku.draft'), count: document.querySelectorAll('#messages .msg').length }));
    check('01 草稿可修改且自动保存', editable.val.endsWith('（我改过）') && editable.stored === editable.val && editable.count === 0, editable);

    // 2. Normal response with partial tool failure, persisted then restored without replay.
    await typeAndSend(page, '正常测试：算 Rating');
    await waitFinished(page);
    const normalDom = await page.evaluate(() => {
      const bot = document.querySelector('#messages .msg.bot:last-child');
      return {
        messages: document.querySelectorAll('#messages .msg').length,
        strong: [...bot.querySelectorAll('.bubble b')].map(e => e.textContent),
        rows: bot.querySelectorAll('.bubble table.md tbody tr').length,
        calcClass: bot.querySelector('.code.calc')?.className || null,
        calcLabel: bot.querySelector('.code.calc .codeLang')?.textContent || null,
        calcBg: bot.querySelector('.code.calc') ? getComputedStyle(bot.querySelector('.code.calc')).backgroundColor : null,
        tools: [...bot.querySelectorAll('.toolItem')].map(i => ({ label: i.querySelector('.toolName')?.textContent, state: i.querySelector('.toolState')?.textContent, reason: i.querySelector('.toolReason')?.textContent || null, title: i.querySelector('.tool')?.getAttribute('title') || null })),
        hint: bot.querySelector('.finishHint')?.textContent || null,
        hintClass: bot.querySelector('.finishHint')?.className || null,
        retryWhole: bot.querySelector('.retryWhole')?.textContent || null,
        live: document.querySelector('#srStatus')?.textContent || '',
        inputValue: document.querySelector('#input').value,
        draft: localStorage.getItem('miruku.draft'),
        chrome: bot.querySelector('.msg')?.innerText || bot.innerText
      };
    });
    await sleep(80);
    normalDom.live = await page.evaluate(() => document.querySelector('#srStatus').textContent);
    check('02 正常回答渲染：粗体/三行表/真实代码样式', normalDom.messages === 2 && normalDom.strong.includes('296') && normalDom.rows === 3, { messages: normalDom.messages, strong: normalDom.strong, rows: normalDom.rows });
    check('02 单行算式使用轻量验算卡而非深色 CODE', normalDom.calcClass === 'code calc' && normalDom.calcLabel === '验算 / 代入', { className: normalDom.calcClass, label: normalDom.calcLabel, bg: normalDom.calcBg });
    equal('02 工具标签/状态/原因', normalDom.tools, [
      { label: '查找歌曲', state: '已完成', reason: null, title: null },
      { label: '搜索 B 站视频', state: '未成功', reason: FAIL_REASON, title: null },
      { label: '计算单曲 Rating', state: '已完成', reason: null, title: null }
    ]);
    check('02 部分失败不再称为全部完成', /部分完成/.test(normalDom.hint || '') && /1 步未成功/.test(normalDom.hint || '') && normalDom.hintClass.includes('partial'), normalDom.hint);
    check('02 部分完成提供整条重试，live 播报失败数量', normalDom.retryWhole === '重试这条' && /1 个步骤没有成功/.test(normalDom.live), { retry: normalDom.retryWhole, live: normalDom.live });
    check('02 发送后清空输入和草稿', normalDom.inputValue === '' && normalDom.draft === null, { value: normalDom.inputValue, draft: normalDom.draft });
    const savedNormal = await stored(page);
    check('02 会话存储落盘（结构化）', savedNormal && savedNormal.v === 1 && savedNormal.messages.length === 2 && savedNormal.messages[1].phase === 'partial' && savedNormal.messages[1].meta.failed === 1 && savedNormal.messages[1].tools[1].reason === FAIL_REASON && savedNormal.messages[1].raw === ANSWER, savedNormal && { session: savedNormal.session, count: savedNormal.messages.length, phase: savedNormal.messages[1].phase, meta: savedNormal.messages[1].meta });
    const reqAfterNormal = evidence.server.streams.length;
    await page.reload({ waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => !!document.querySelector('#messages .msg.bot .finishHint'), { timeout: 8000 });
    const restoredNormal = await page.evaluate(() => {
      const bot = document.querySelector('#messages .msg.bot:last-child');
      return { messages: document.querySelectorAll('#messages .msg').length, userText: document.querySelector('#messages .msg.user .bubble')?.innerText, strong: [...bot.querySelectorAll('.bubble b')].map(e => e.textContent), rows: bot.querySelectorAll('.bubble table.md tbody tr').length, calcLabel: bot.querySelector('.code.calc .codeLang')?.textContent, tools: [...bot.querySelectorAll('.toolItem')].map(i => ({ label: i.querySelector('.toolName')?.textContent, state: i.querySelector('.toolState')?.textContent, reason: i.querySelector('.toolReason')?.textContent || null })), hint: bot.querySelector('.finishHint')?.textContent, retry: bot.querySelector('.retryWhole')?.textContent || null, welcomeHidden: document.querySelector('#welcome').hidden, hasConv: document.body.classList.contains('has-conversation'), inputValue: document.querySelector('#input').value };
    });
    check('02 刷新后完整恢复且不重发请求', evidence.server.streams.length === reqAfterNormal && restoredNormal.messages === 2 && restoredNormal.userText === '正常测试：算 Rating' && restoredNormal.strong.includes('296') && restoredNormal.rows === 3 && restoredNormal.calcLabel === '验算 / 代入' && restoredNormal.tools[1].reason === FAIL_REASON && /部分完成/.test(restoredNormal.hint) && restoredNormal.retry === '重试这条' && restoredNormal.welcomeHidden && restoredNormal.hasConv && restoredNormal.inputValue === '', { ...restoredNormal, streamsAdded: evidence.server.streams.length - reqAfterNormal });

    // 3. Refresh while streaming preserves the partial text as explicitly incomplete; retry reuses the user bubble.
    await resetPage(page);
    mode = 'hold';
    const beforeHold = evidence.server.streams.length;
    await typeAndSend(page, '半截也保存');
    await page.waitForFunction(() => { const b = document.querySelector('#messages .msg.bot .bubble'); return b && b.innerText.includes('先看结论') && b.querySelector('b'); }, { timeout: 8000 });
    await page.waitForFunction(() => [...document.querySelectorAll('#messages .msg.bot .toolItem')].some(i => i.querySelector('.tool.fail') && i.querySelector('.toolReason')), { timeout: 8000 });
    const beforeReloadHold = evidence.server.streams.length;
    await page.reload({ waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => !!document.querySelector('#messages .msg.bot .errTitle'), { timeout: 8000 });
    await sleep(120);
    const cut = await page.evaluate(() => {
      const bot = document.querySelector('#messages .msg.bot:last-child');
      return { messages: document.querySelectorAll('#messages .msg').length, text: bot.querySelector('.bubble').innerText, strong: [...bot.querySelectorAll('.bubble b')].map(e => e.textContent), headline: bot.querySelector('.errTitle')?.textContent, detail: bot.querySelector('.err')?.innerText, toolState: [...bot.querySelectorAll('.toolState')].map(e => e.textContent), toolReason: [...bot.querySelectorAll('.toolReason')].map(e => e.textContent), retry: bot.querySelector('.err .retry')?.textContent, ariaBusy: bot.getAttribute('aria-busy') };
    });
    check('03 刷新中断的流：保留半截正文并标为可能不完整', cut.messages === 2 && cut.strong.includes('296') && cut.headline === '回答可能不完整' && /只保留了已收到的内容/.test(cut.detail) && cut.retry === '重试这条' && cut.ariaBusy === null, cut);
    check('03 中断的工具步骤不会永远显示进行中', cut.toolState.includes('未成功') && cut.toolReason.some(r => /还没返回结果/.test(r)), { states: cut.toolState, reasons: cut.toolReason });
    const cutStored = await stored(page);
    check('03 恢复后的归一化状态写回存储', cutStored.messages[1].phase === 'error' && cutStored.messages[1].error.headline === '回答可能不完整' && cutStored.messages[1].tools.map(t => t.status).join(',') === 'ok,fail,fail' && cutStored.messages[1].raw.includes('先看结论'), { phase: cutStored.messages[1].phase, error: cutStored.messages[1].error, tools: cutStored.messages[1].tools.map(t => t.status) });
    await page.reload({ waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => !!document.querySelector('#messages .msg.bot .errTitle'), { timeout: 8000 });
    check('03 再次刷新仍保持已标记状态、不重复渲染', (await page.evaluate(() => ({ count: document.querySelectorAll('#messages .msg').length, title: document.querySelector('#messages .msg.bot .errTitle').textContent }))).count === 2);
    mode = 'normal';
    const beforeRetry = evidence.server.streams.length;
    await page.click('#messages .msg.bot .err .retry');
    await waitFinished(page);
    await sleep(100);
    const retried = await page.evaluate(() => ({ users: document.querySelectorAll('#messages .msg.user').length, bots: document.querySelectorAll('#messages .msg.bot').length, hint: document.querySelector('#messages .msg.bot .finishHint')?.textContent, errors: document.querySelectorAll('#messages .errTitle').length, text: document.querySelector('#messages .msg.bot .bubble').innerText }));
    const retryReq = evidence.server.streams[evidence.server.streams.length - 1];
    check('03 重试复用原用户气泡且不新增重复问题', evidence.server.streams.length === beforeRetry + 1 && retried.users === 1 && retried.bots === 1 && retried.errors === 0 && /部分完成/.test(retried.hint) && retryReq.body.message === '半截也保存' && retried.text.includes('单曲 Rating 是 296'), { ...retried, sentMessage: retryReq.body.message, streamsBeforeRetry: beforeRetry, after: evidence.server.streams.length });

    // 4. Stopped generation persists and restores as stopped.
    await resetPage(page);
    mode = 'hold';
    await typeAndSend(page, '停止测试');
    await page.waitForFunction(() => document.querySelector('.msg.bot .bubble')?.innerText.includes('先看结论'), { timeout: 8000 });
    await page.waitForFunction(() => { const s = document.querySelector('#stop'); return s && !s.hidden; }, { timeout: 8000 });
    await page.click('#stop');
    await page.waitForFunction(() => document.querySelector('.msg.bot .errTitle')?.textContent === '已停止生成', { timeout: 8000 });
    const stopDom = await page.evaluate(() => ({ title: document.querySelector('.msg.bot .errTitle').textContent, detail: document.querySelector('.msg.bot .err').innerText, text: document.querySelector('.msg.bot .bubble').innerText, stopHidden: document.querySelector('#stop').hidden, sendHidden: document.querySelector('#send').hidden }));
    const stopSaved = await stored(page);
    check('04 停止生成给出结果并持久化', stopDom.title === '已停止生成' && /已经取消/.test(stopDom.detail) && stopDom.text.includes('先看结论') && stopSaved.messages[1].phase === 'error' && stopSaved.messages[1].error.headline === '已停止生成' && stopSaved.messages[1].raw.includes('先看结论'), { dom: { title: stopDom.title, detail: stopDom.detail }, stored: { phase: stopSaved.messages[1].phase, error: stopSaved.messages[1].error } });
    await page.reload({ waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => !!document.querySelector('.msg.bot .errTitle'), { timeout: 8000 });
    const stopRestored = await page.evaluate(() => ({ title: document.querySelector('.msg.bot .errTitle').textContent, text: document.querySelector('.msg.bot .bubble').innerText, retry: document.querySelector('.msg.bot .err .retry')?.textContent }));
    check('04 刷新后仍是已停止的半截回答', stopRestored.title === '已停止生成' && stopRestored.text.includes('先看结论') && stopRestored.retry === '重试这条', stopRestored);
    mode = 'normal';

    // 5. Auth error persists, action opens a real modal, focus is contained, Esc restores focus.
    await resetPage(page);
    mode = 'auth';
    await typeAndSend(page, '需要口令的问题');
    await page.waitForFunction(() => document.querySelector('.msg.bot .errTitle')?.textContent === '需要访问口令', { timeout: 8000 });
    const authSaved = await stored(page);
    check('05 口令错误持久化并保存动作类型', authSaved.messages[1].phase === 'error' && authSaved.messages[1].error.actionLabel === '填写访问口令' && authSaved.messages[1].error.actionKind === 'settings' && authSaved.messages[1].error.retryable === false, authSaved.messages[1].error);
    await page.reload({ waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => !!document.querySelector('.msg.bot .err .retry'), { timeout: 8000 });
    const authRestored = await page.evaluate(() => ({ title: document.querySelector('.msg.bot .errTitle').textContent, action: document.querySelector('.msg.bot .err .retry')?.textContent, user: document.querySelector('.msg.user .bubble')?.innerText }));
    check('05 刷新后错误标题、动作和原问题保留', authRestored.title === '需要访问口令' && authRestored.action === '填写访问口令' && authRestored.user === '需要口令的问题', authRestored);
    await page.click('.msg.bot .err .retry');
    await page.waitForFunction(() => !document.querySelector('#settings').hidden, { timeout: 3000 });
    const modalOpen = await page.evaluate(() => {
      const s = document.querySelector('#settings'); const cs = getComputedStyle(s); const scrim = document.querySelector('#settingsScrim');
      return { role: s.getAttribute('role'), modal: s.getAttribute('aria-modal'), labelledby: s.getAttribute('aria-labelledby'), title: document.querySelector('#' + s.getAttribute('aria-labelledby'))?.textContent, activeId: document.activeElement.id, scrimHidden: scrim.hidden, scrimDisplay: getComputedStyle(scrim).display, scrimBg: getComputedStyle(scrim).backgroundColor, topInert: document.querySelector('.topbar').inert, mainInert: document.querySelector('main').inert, expanded: document.querySelector('#btnSettings').getAttribute('aria-expanded'), overflow: getComputedStyle(document.querySelector('#settings')).overflowY, panelH: s.getBoundingClientRect().height, innerH: innerHeight };
    });
    check('05 设置是带标题的模态对话框，背景 inert，初始焦点入口令', modalOpen.role === 'dialog' && modalOpen.modal === 'true' && modalOpen.labelledby && modalOpen.title && modalOpen.activeId === 'tokenInput' && !modalOpen.scrimHidden && modalOpen.topInert && modalOpen.mainInert && modalOpen.expanded === 'true', modalOpen);
    const trail = [];
    for (let i = 0; i < 4; i++) { await page.keyboard.press('Tab'); trail.push(await page.evaluate(() => ({ id: document.activeElement.id, inside: document.querySelector('#settings').contains(document.activeElement) }))); }
    const insideAll = trail.every(x => x.inside);
    check('05 Tab 焦点圈定在设置内', insideAll, trail);
    await page.keyboard.press('Escape');
    await page.waitForFunction(() => document.querySelector('#settings').hidden, { timeout: 3000 });
    const modalClosed = await page.evaluate(() => ({ hidden: document.querySelector('#settings').hidden, scrimHidden: document.querySelector('#settingsScrim').hidden, topInert: document.querySelector('.topbar').inert, mainInert: document.querySelector('main').inert, activeClass: document.activeElement.className, activeText: document.activeElement.textContent, expanded: document.querySelector('#btnSettings').getAttribute('aria-expanded'), inertSupported: 'inert' in HTMLElement.prototype }));
    check('05 Esc 关闭模态并归还焦点到触发动作', modalClosed.hidden && modalClosed.scrimHidden && !modalClosed.topInert && !modalClosed.mainInert && modalClosed.activeClass.includes('retry') && modalClosed.activeText === '填写访问口令' && modalClosed.expanded === 'false', modalClosed);
    await page.click('#btnSettings');
    await page.waitForFunction(() => !document.querySelector('#settings').hidden, { timeout: 3000 });
    const wide = await page.evaluate(() => ({ w: document.querySelector('#settings').getBoundingClientRect().width, h: document.querySelector('#settings').getBoundingClientRect().height, vw: innerWidth, vh: innerHeight, overflowY: getComputedStyle(document.querySelector('#settings')).overflowY }));
    check('05 桌面设置面板宽度合理且不会被视口截断', wide.w <= 520 && wide.h < wide.vh && wide.vw >= 1280, wide);
    await page.evaluate(() => document.querySelector('#settingsScrim').click());
    await page.waitForFunction(() => document.querySelector('#settings').hidden, { timeout: 3000 });
    const scrimCloseFocus = await page.evaluate(() => document.activeElement.id);
    check('05 点击遮罩关闭并归还焦点到设置按钮', scrimCloseFocus === 'btnSettings', scrimCloseFocus);
    mode = 'normal';

    // 6. New conversation confirmation keeps or clears, including draft + persisted model + server reset.
    await resetPage(page);
    await typeAndSend(page, '新对话确认测试');
    await waitFinished(page);
    const sessionBefore = (await stored(page)).session;
    const resetsBefore = evidence.server.resets.length;
    await page.evaluate(() => { window.confirm = () => false; document.querySelector('#btnNew').click(); });
    await sleep(120);
    const afterCancel = await page.evaluate(() => ({ count: document.querySelectorAll('#messages .msg').length, stored: !!sessionStorage.getItem('miruku.conversation'), welcomeHidden: document.querySelector('#welcome').hidden }));
    check('06 取消新对话保留消息与存储', afterCancel.count === 2 && afterCancel.stored && afterCancel.welcomeHidden, afterCancel);
    await page.evaluate(() => { document.querySelector('#input').value = '尚未发送的草稿'; document.querySelector('#input').dispatchEvent(new Event('input', { bubbles: true })); });
    await page.evaluate(() => { window.confirm = () => true; document.querySelector('#btnNew').click(); });
    await page.waitForFunction(() => document.querySelector('#toast')?.textContent === '已开始新对话' && !document.querySelector('#toast').hidden, { timeout: 3000 });
    await sleep(120);
    const afterConfirm = await page.evaluate(() => ({ messages: document.querySelector('#messages').children.length, welcome: document.querySelector('#welcome').hidden, convo: sessionStorage.getItem('miruku.conversation'), draft: localStorage.getItem('miruku.draft'), input: document.querySelector('#input').value, active: document.activeElement.id, hasConv: document.body.classList.contains('has-conversation'), welcomeVisible: !document.querySelector('#welcome').hidden, toast: document.querySelector('#toast').textContent }));
    const sessionAfter = await page.evaluate(() => stateDebug = null).catch(() => null);
    check('06 确认后清空消息、草稿与会话存储并回到欢迎页', afterConfirm.messages === 0 && afterConfirm.convo === null && afterConfirm.draft === null && afterConfirm.input === '' && afterConfirm.welcome === false && afterConfirm.welcomeVisible && afterConfirm.active === 'input' && !afterConfirm.hasConv && afterConfirm.toast === '已开始新对话', afterConfirm);
    await sleep(150);
    check('06 通知服务端重置旧 session', evidence.server.resets.length === resetsBefore + 1 && evidence.server.resets[evidence.server.resets.length - 1].session_id === sessionBefore, { resetsBefore, resetsAfter: evidence.server.resets.length, reset: evidence.server.resets[evidence.server.resets.length - 1], oldSession: sessionBefore });
    await page.reload({ waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => { const i = document.querySelector('#input'); return !!(i && !i.disabled); }, { timeout: 8000 });
    await sleep(150);
    check('06 新对话后刷新是干净欢迎页', (await page.evaluate(() => ({ msgs: document.querySelectorAll('#messages .msg').length, welcome: !document.querySelector('#welcome').hidden }))).msgs === 0);

    // 7. Corrupt/invalid storage and hostile stored fields.
    await resetPage(page);
    await page.evaluate(() => sessionStorage.setItem('miruku.conversation', '{broken'));
    await page.reload({ waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => { const i = document.querySelector('#input'); return !!(i && !i.disabled); }, { timeout: 8000 });
    const corrupt = await page.evaluate(() => ({ key: sessionStorage.getItem('miruku.conversation'), msgs: document.querySelectorAll('#messages .msg').length, welcome: !document.querySelector('#welcome').hidden }));
    check('07 坏 JSON 被安全丢弃并正常欢迎', corrupt.key === null && corrupt.msgs === 0 && corrupt.welcome, corrupt);
    const poison = {
      v: 1, session: 'xss-session', extra: { ignored: true },
      messages: [
        { role: 'user', text: '<img id="pwn-user" src=x onerror="window.__xss=1">', time: '23:59', __proto__: { polluted: true } },
        { role: 'bot', question: 'q', raw: '<img id="pwn-raw" src=x onerror="window.__xss=2"> [bad](javascript:window.__xss=3) <a id="pwn-link" href="javascript:window.__xss=4">x</a>\n\n```html\n<script id="pwn-script">window.__xss=5</script>\n```', time: '00:00', phase: 'done', tools: [{ name: '<img id="pwn-tool" src=x onerror="window.__xss=6">', label: '<svg id="pwn-label" onload="window.__xss=7"></svg>', status: 'fail', reason: '<img id="pwn-reason" src=x onerror="window.__xss=8">' }], meta: { secs: 1.234, steps: 1, failed: 1 }, error: null },
        { role: 'bot', question: 'q2', raw: '', time: 'not-a-time', phase: 'error', tools: [{ name: 'bilibili_search', status: 'run' }], meta: {}, error: { headline: '<img id="pwn-head" src=x onerror="window.__xss=9">', detail: '<img id="pwn-detail" src=x onerror="window.__xss=10">', retryable: true, actionLabel: '<img id="pwn-act" src=x onerror="window.__xss=11">', actionKind: 'settings' } },
        { role: 'developer', text: 'must be ignored' },
        null, 17, { role: 'bot', phase: 'evil', raw: 5, tools: 'no', question: '<img id="pwn-question" src=x onerror="window.__xss=12">', error: { headline: {}, detail: [] } }
      ]
    };
    await page.evaluate(p => {
      sessionStorage.setItem('miruku.conversation', JSON.stringify(p));
      // Keep the outgoing QA page's pagehide flush from overwriting the poison payload.
      Storage.prototype.setItem = function(){ throw new Error('QA: freeze poison payload'); };
      Storage.prototype.removeItem = function(){ throw new Error('QA: freeze poison payload'); };
    }, poison);
    await page.reload({ waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => !!document.querySelector('#messages .msg.bot .finishHint'), { timeout: 8000 });
    await sleep(300);
    const xss = await page.evaluate(() => ({
      flag: window.__xss, polluted: ({}).polluted,
      injectedIds: ['pwn-user', 'pwn-raw', 'pwn-link', 'pwn-script', 'pwn-tool', 'pwn-label', 'pwn-reason', 'pwn-head', 'pwn-detail', 'pwn-act', 'pwn-question'].filter(id => document.getElementById(id)),
      imgs: document.querySelectorAll('#messages img').length, svgs: document.querySelectorAll('#messages svg:not(svg.toolIco)').length, toolIcons: [...document.querySelectorAll('#messages svg.toolIco')].filter(s => s.getAttribute('aria-hidden') === 'true' && s.children.length === 1 && s.firstElementChild.tagName.toLowerCase() === 'path').length, scripts: document.querySelectorAll('#messages script').length,
      msgs: document.querySelectorAll('#messages .msg').length,
      user: document.querySelector('#messages .msg.user .bubble')?.textContent,
      botRaw: document.querySelectorAll('#messages .msg.bot .bubble')[0]?.textContent,
      toolLabel: document.querySelectorAll('#messages .msg.bot .toolName')[0]?.textContent,
      toolReason: document.querySelectorAll('#messages .msg.bot .toolReason')[0]?.textContent,
      errHead: document.querySelectorAll('#messages .msg.bot .errTitle')[0]?.textContent,
      errDetail: document.querySelectorAll('#messages .msg.bot .err')[0]?.textContent,
      badAction: [...document.querySelectorAll('#messages .msg.bot .err .retry')].map(b => b.textContent),
      links: [...document.querySelectorAll('#messages a')].map(a => a.getAttribute('href')),
      stored: JSON.parse(sessionStorage.getItem('miruku.conversation') || 'null')
    }));
    check('07 存储型 XSS 载荷只作为文本显示（内建工具状态 SVG 图标不计入注入）', xss.flag === undefined && xss.injectedIds.length === 0 && xss.imgs === 0 && xss.svgs === 0 && xss.toolIcons === 2 && xss.scripts === 0 && xss.polluted === undefined, { flag: xss.flag, injectedIds: xss.injectedIds, imgs: xss.imgs, svgs: xss.svgs, toolIcons: xss.toolIcons, scripts: xss.scripts });
    check('07 非法条目被拒，合法正文/工具/错误按纯文本重建', xss.msgs === 4 && /<img id="pwn-user"/.test(xss.user) && /<img id="pwn-raw"/.test(xss.botRaw) && xss.toolLabel === '<svg id="pwn-label" onload="window.__xss=7"></svg>' && xss.toolReason.startsWith('<img id="pwn-reason"') && xss.errHead.startsWith('<img id="pwn-head"') && xss.badAction.length === 1 && xss.badAction[0] === '重试这条' && !(xss.links || []).some(h => /javascript:/i.test(h || '')), { msgs: xss.msgs, toolLabel: xss.toolLabel, badAction: xss.badAction, links: xss.links });
    check('07 归一化字段约束（时长/步骤/时间/未知工具/刷新中步骤）', xss.stored && xss.stored.messages.length === 4 && xss.stored.messages[1].meta.secs === 1.2 && xss.stored.messages[1].question === 'q' && xss.stored.messages[2].time !== 'not-a-time' && /^\d{2}:\d{2}$/.test(xss.stored.messages[2].time) && xss.stored.messages[2].tools[0].status === 'fail' && /没有收到完成结果/.test(xss.stored.messages[2].tools[0].reason) && xss.stored.messages[2].error.actionKind === null && xss.stored.messages[3].question === '<img id="pwn-question" src=x onerror="window.__xss=12">' && xss.stored.messages[3].raw === '' && xss.stored.messages[3].error.headline === '回答没有完成', xss.stored && xss.stored.messages.map(m => ({ role: m.role, q: m.question, phase: m.phase, meta: m.meta, time: m.time, tools: m.tools, error: m.error && { h: m.error.headline, kind: m.error.actionKind } })));
    const errorsAfterXss = consoleByPage.get('main');
    check('07 恢复恶意/损坏存储无未捕获错误', errorsAfterXss.pageErrors.length === 0, errorsAfterXss.pageErrors);

    // 8. Storage unavailable/quota full: no crash, explicit warning, visible answer retained.
    await resetPage(page);
    const storeFailScript = function () {
      const orig = Storage.prototype.setItem;
      Storage.prototype.setItem = function (k, v) {
        if (this === sessionStorage && k === 'miruku.conversation') throw new DOMException('Quota exceeded (QA fixture)', 'QuotaExceededError');
        return orig.call(this, k, v);
      };
    };
    const p2 = await openPage('quota', 1280, 800, storeFailScript);
    mode = 'normal';
    await p2.evaluate(() => { try { localStorage.clear(); sessionStorage.clear(); } catch (_) {} });
    await typeAndSend(p2, '存储满也要回答');
    await waitFinished(p2);
    await p2.waitForFunction(() => { const t = document.querySelector('#toast'); return t && !t.hidden && /会话存储不可用|已满/.test(t.textContent); }, { timeout: 4000 });
    const quota = await p2.evaluate(() => ({ toast: document.querySelector('#toast').textContent, toastHidden: document.querySelector('#toast').hidden, msgs: document.querySelectorAll('#messages .msg').length, reply: document.querySelector('#messages .msg.bot .bubble').innerText, hint: document.querySelector('#messages .msg.bot .finishHint')?.textContent || null, rawStored: sessionStorage.getItem('miruku.conversation') }));
    check('08 会话存储不可用时有明确提示且当前回答完整留在页面', /会话存储不可用|已满/.test(quota.toast) && quota.msgs === 2 && quota.reply.includes('单曲 Rating 是 296') && quota.rawStored === null, { toast: quota.toast, msgs: quota.msgs, rawStored: quota.rawStored, hint: quota.hint });
    check('08 配额异常无未捕获页面错误', consoleByPage.get('quota').pageErrors.length === 0, consoleByPage.get('quota').pageErrors);
    await p2.close();

    // 9. Desktop rail focus ring contrast.
    await resetPage(page);
    await page.keyboard.press('Tab');
    const trailLight = [];
    for (let i = 0; i < 7; i++) { await page.keyboard.press('Tab'); trailLight.push(await page.evaluate(() => { const a = document.activeElement; const s = getComputedStyle(a); const parse = bg => { const v = (bg.match(/[\d.]+/g) || []).map(Number); return v.length >= 3 ? [v[0], v[1], v[2], v.length > 3 ? v[3] : 1] : null; }; let p = a.parentElement, layers = []; while (p) { const c = parse(getComputedStyle(p).backgroundColor); if (c && c[3] > 0) { layers.push(c); if (c[3] >= 1) break; } p = p.parentElement; } const base = layers.length ? layers[layers.length - 1] : [0, 0, 0, 1]; let eff = [base[0], base[1], base[2]]; for (let j = layers.length - 2; j >= 0; j--) { const l = layers[j]; eff = [l[0] * l[3] + eff[0] * (1 - l[3]), l[1] * l[3] + eff[1] * (1 - l[3]), l[2] * l[3] + eff[2] * (1 - l[3])]; } return { id: a.id || a.className, outline: s.outlineColor, style: s.outlineStyle, offset: s.outlineOffset, parentBg: 'rgb(' + eff.map(Math.round).join(', ') + ')' }; }).catch(() => null)); if (!trailLight[trailLight.length - 1]) break; }
    const railFocus = trailLight.filter(x => ['btnNew', 'btnTheme', 'btnSettings'].includes(x.id));
    evidence.railFocus = railFocus.map(x => ({ ...x, ratio: ratio(x.outline, x.parentBg) }));
    // The status dock is a 7% white wash over the navy rail. Composite translucent ancestor
    // layers before measuring (an rgba() string alone is not a background colour); then assert
    // every focused rail control, including the region select that previously went unchecked.
    const requiredRailFocus = ['btnNew', 'btnTheme', 'btnSettings'];
    check('09 亮色侧栏键盘焦点环对背景 >= 3:1', railFocus.length === 3 && requiredRailFocus.every(id => railFocus.some(x => x.id === id && x.style === 'solid' && ratio(x.outline, x.parentBg) >= 3)) && railFocus.every(x => x.style === 'solid' && ratio(x.outline, x.parentBg) >= 3), evidence.railFocus);
    await page.evaluate(() => document.querySelector('#btnSettings').click());
    await page.waitForFunction(() => !document.querySelector('#settings').hidden, { timeout: 3000 });
    await page.focus('#selRegion');
    const regionFocus = await page.evaluate(() => {
      const s = getComputedStyle(document.querySelector('#selRegion'));
      return { borderColor: s.borderColor, borderWidth: s.borderWidth, boxShadow: s.boxShadow, bg: s.backgroundColor, inSettings: !!document.querySelector('#settings #selRegion') };
    });
    check('09 设置内的推荐地区下拉仍可键盘聚焦，焦点环清晰且位于设置内', regionFocus.inSettings && regionFocus.borderColor === 'rgb(0, 47, 167)' && parseFloat(regionFocus.borderWidth) >= 1 && regionFocus.boxShadow !== 'none' && ratio(regionFocus.borderColor, regionFocus.bg) >= 3, regionFocus);
    await page.evaluate(() => document.querySelector('#settingsScrim').click());
    await page.waitForFunction(() => document.querySelector('#settings').hidden, { timeout: 3000 });

    // 10. Real-code block keeps dark CODE treatment (calc heuristic does not overreach).
    await resetPage(page);
    mode = 'code';
    await typeAndSend(page, '给一段代码');
    await waitFinished(page);
    const codeDom = await page.evaluate(() => ({ cls: document.querySelector('.code')?.className, label: document.querySelector('.code .codeLang')?.textContent, text: document.querySelector('.code code')?.textContent }));
    check('10 真代码块保留「代码」深色样式，不误判为验算', codeDom.cls === 'code' && codeDom.label === '代码' && codeDom.text.includes('const answer = 42'), codeDom);
    mode = 'normal';

    // R-01: wait for `msgIn` and the card's colour transition to settle, then confirm it
    // was still settled after the capture (evidence is kept in qa-report.json).
    evidence.desktopFinalState = await waitEntrySettled(page);
    await page.screenshot({ path: path.join(OUT, 'desktop-final-state.png') });
    evidence.desktopFinalState.afterCapture = await page.evaluate(() => {
      const rows = [...document.querySelectorAll('#messages .msg')];
      const code = document.querySelector('#messages .msg.bot:last-child .code:not(.calc)');
      return {
        msgs: rows.map(m => ({ cls: m.className, opacity: getComputedStyle(m).opacity, transform: getComputedStyle(m).transform })),
        codeBg: code ? getComputedStyle(code).backgroundColor : null,
        runningAnimations: rows.flatMap(m => m.getAnimations({ subtree: true })).filter(a => a.playState === 'running' || a.playState === 'pending').length
      };
    });
    await page.close();

    // 11. Mobile 390 x 844: one-line header, labelled icon actions, compact composer.
    healthMock = true;
    const m = await openPage('mobile', 390, 844, function () { try { localStorage.setItem('miruku.mock', '1'); } catch (_) {} });
    await m.waitForFunction(() => document.querySelector('#mockToggle')?.checked === true, { timeout: 5000 });
    await sleep(150);
    const mobileHome = await m.evaluate(() => {
      const actions = [...document.querySelectorAll('.actions .iconBtn')];
      const out = { innerWidth, docScrollWidth: document.documentElement.scrollWidth, bodyScrollWidth: document.body.scrollWidth, statusDock: !!document.querySelector('#statusDock,.statusBar,.regionChip,#statusToggle'), statusChips: document.querySelectorAll('[id^="chip"]').length, suggestionHead: !!document.querySelector('.suggestionHead,.sugHint'), mockSynced: document.querySelector('#mockToggle').checked, brandOnly: document.querySelector('.brand')?.children.length === 1 && document.querySelector('.brand h1')?.textContent === 'Milk', actions: actions.map(b => { const r = b.getBoundingClientRect(); return { id: b.id, w: r.width, h: r.height, left: r.left, right: r.right, label: b.innerText.trim(), shortDisplay: getComputedStyle(b.querySelector('.labelShort')).display, aria: b.getAttribute('aria-label') }; }), header: document.querySelector('.topbar').getBoundingClientRect().toJSON(), overflowEls: [...document.querySelectorAll('body *')].filter(e => { const c = getComputedStyle(e), r = e.getBoundingClientRect(); return c.display !== 'none' && c.visibility !== 'hidden' && r.width > 0 && r.height > 0 && (r.right > innerWidth + 0.75 || r.left < -0.75) && !e.matches('.skip,.sr-only'); }).map(e => e.id || e.className || e.tagName).slice(0, 10) };
      return out;
    });
    const mobileFacts = await m.evaluate(() => ({
      labels: [...document.querySelectorAll('#statusFacts dt')].map(e => e.textContent.trim()),
      rows: [...document.querySelectorAll('#statusFacts .fact')].map(f => { const dd = f.querySelector('dd'), cs = getComputedStyle(f), r = f.getBoundingClientRect(), hr = document.querySelector('.topbar').getBoundingClientRect(); return { label: f.querySelector('dt').textContent.trim(), value: dd.textContent.trim(), bg: cs.backgroundColor, border: cs.borderTopWidth, shadow: cs.boxShadow, decoration: f.querySelectorAll('.dot,svg,img,canvas').length, inside: r.left >= hr.left - 0.75 && r.right <= hr.right + 0.75 && r.top >= hr.top - 0.75 && r.bottom <= hr.bottom + 0.75, clipped: dd.scrollWidth > dd.clientWidth + 1 }; })
    }));
    const mobileFactsOk = mobileFacts.labels.join('|') === '服务|模型|数据|版本|地区' && mobileFacts.rows.length === 5 && mobileFacts.rows.every((f, i) => f.value === ['在线', 'deepseek-flash', '1817 曲 / 7455 谱', 'v1.0.0', '国服'][i] && f.bg === 'rgba(0, 0, 0, 0)' && f.border === '0px' && f.shadow === 'none' && f.decoration === 0 && f.inside && !f.clipped);
    check('11 390 宽顶栏含 Milk、三操作与两行无装饰关键事实，无旧状态卡/多余小字且不横向溢出', mobileFactsOk && mobileHome.statusDock === false && mobileHome.statusChips === 0 && mobileHome.suggestionHead === false && mobileHome.mockSynced === true && mobileHome.brandOnly === true && mobileHome.header.height <= 114 && mobileHome.docScrollWidth <= 390 && mobileHome.bodyScrollWidth <= 390, { header: mobileHome.header, facts: mobileFacts, statusDock: mobileHome.statusDock, suggestionHead: mobileHome.suggestionHead, mockSynced: mobileHome.mockSynced, overflowEls: mobileHome.overflowEls });
    check('11 三个头部图标按钮都有可见中文微标签且触控 >= 44', mobileHome.actions.length === 3 && mobileHome.actions.every(a => /[\u4e00-\u9fff]/.test(a.label) && a.label.length <= 3 && a.shortDisplay !== 'none' && a.w >= 44 && a.h >= 44 && a.right <= 390), mobileHome.actions);
    await m.screenshot({ path: path.join(OUT, 'mobile-390-mock-home.png') });
    await typeAndSend(m, '手机上也保存');
    await waitFinished(m);
    await sleep(180);
    const mobileReply = await m.evaluate(() => {
      const comp = document.querySelector('.composer').getBoundingClientRect(); const log = document.querySelector('#log').getBoundingClientRect(); const bot = document.querySelector('.msg.bot:last-child');
      return { placeholder: document.querySelector('#input').placeholder, composerH: comp.height, logH: log.height, logBottom: log.bottom, composerTop: comp.top, codeCls: bot.querySelector('.code')?.className, codeLabel: bot.querySelector('.code .codeLang')?.textContent, codeBg: bot.querySelector('.code.calc') ? getComputedStyle(bot.querySelector('.code.calc')).backgroundColor : null, codeInk: bot.querySelector('.code.calc pre') ? getComputedStyle(bot.querySelector('.code.calc pre')).color : null, hint: bot.querySelector('.finishHint')?.textContent, reason: bot.querySelector('.toolReason')?.innerText, overflow: [...document.querySelectorAll('.msg.bot *')].filter(e => { const r = e.getBoundingClientRect(); const c = getComputedStyle(e); return c.display !== 'none' && r.width > 0 && (r.right > innerWidth + 0.75 || r.left < -0.75); }).map(e => e.className || e.tagName).slice(0, 10), docWidth: document.documentElement.scrollWidth, bodyWidth: document.body.scrollWidth, retryBotText: document.querySelector('.retryWhole')?.textContent };
    });
    check('11 手机有会话后改用紧凑占位并释放阅读高度', mobileReply.placeholder === '问定数、Rating 或练习曲…' && mobileReply.composerTop >= mobileReply.logBottom - 0.75 && mobileReply.composerH < 165 && mobileReply.logH > 525, { placeholder: mobileReply.placeholder, composerH: mobileReply.composerH, logH: mobileReply.logH, logBottom: mobileReply.logBottom, composerTop: mobileReply.composerTop });
    check('11 手机验算卡为纸面轻样式且无横向溢出', mobileReply.codeCls === 'code calc' && mobileReply.codeLabel === '验算 / 代入' && mobileReply.codeBg === 'rgb(223, 231, 244)' && mobileReply.codeInk === 'rgb(10, 31, 61)' && mobileReply.docWidth <= 390 && mobileReply.reason.includes('这次计算不受影响'), { codeCls: mobileReply.codeCls, label: mobileReply.codeLabel, bg: mobileReply.codeBg, ink: mobileReply.codeInk, docWidth: mobileReply.docWidth, overflow: mobileReply.overflow });
    await m.screenshot({ path: path.join(OUT, 'mobile-390-partial.png') });
    const mSavedBefore = await stored(m);
    const mReqBefore = evidence.server.streams.length;
    await m.reload({ waitUntil: 'domcontentloaded' });
    await m.waitForFunction(() => !!document.querySelector('#messages .msg.bot .finishHint'), { timeout: 8000 });
    await sleep(200);
    const mRestored = await m.evaluate(() => ({ msgs: document.querySelectorAll('#messages .msg').length, placeholder: document.querySelector('#input').placeholder, text: document.querySelector('.msg.bot .bubble').innerText, hint: document.querySelector('.finishHint')?.textContent, rowsDisplay: [...document.querySelectorAll('.bubble table.md tbody tr')].map(r => getComputedStyle(r).display), labels: [...document.querySelectorAll('.bubble table.md td')].slice(0, 5).map(c => getComputedStyle(c, '::before').content), reason: document.querySelector('.toolReason')?.innerText, overflow: [...document.querySelectorAll('body *')].filter(e => { const r = e.getBoundingClientRect(); const c = getComputedStyle(e); return c.display !== 'none' && c.visibility !== 'hidden' && r.width > 0 && r.height > 0 && (r.right > innerWidth + 0.75 || r.left < -0.75) && !e.matches('.skip,.sr-only'); }).map(e => e.id || e.className || e.tagName).slice(0, 10), log: document.querySelector('#log').getBoundingClientRect().toJSON(), composer: document.querySelector('.composer').getBoundingClientRect().toJSON(), docWidth: document.documentElement.scrollWidth }));
    check('11 手机刷新恢复：紧凑排版、卡片表、失败原因、部分完成都保留', evidence.server.streams.length === mReqBefore && mSavedBefore.messages[1].phase === 'partial' && mRestored.msgs === 2 && mRestored.placeholder === '问定数、Rating 或练习曲…' && mRestored.text.includes('单曲 Rating 是 296') && /部分完成/.test(mRestored.hint) && mRestored.rowsDisplay.length === 3 && mRestored.rowsDisplay.every(d => d === 'grid') && mRestored.reason.includes('这次计算不受影响') && mRestored.overflow.length === 0 && mRestored.docWidth <= 390, { msgs: mRestored.msgs, placeholder: mRestored.placeholder, rowsDisplay: mRestored.rowsDisplay, labels: mRestored.labels, overflow: mRestored.overflow, logH: mRestored.log.height, composerH: mRestored.composer.height, streamsAdded: evidence.server.streams.length - mReqBefore });
    await m.screenshot({ path: path.join(OUT, 'mobile-390-restored.png') });
    await m.close();
    healthMock = false;

    // 12. No uncaught errors or unexpected failed requests in main flow.
    const mainLogs = consoleByPage.get('main');
    // The auth scenario deliberately returns 401 and Chromium logs the missing favicon; neither is an app fault.
    const unexpectedConsole = mainLogs.consoleErrors.filter(t => !(/status of 401|chat failed: Error: HTTP 401|status of 404|Failed to load resource.*favicon/.test(t)));
    check('12 主流程无未捕获异常、无意外控制台错误', mainLogs.pageErrors.length === 0 && unexpectedConsole.length === 0, { pageErrors: mainLogs.pageErrors, unexpectedConsole, expectedProbeLogs: mainLogs.consoleErrors.filter(t => !unexpectedConsole.includes(t)) });

    // 13. Quiet maimai recognition: only the Milk title at top-left (no eyebrow/subtitle/decor),
    // real difficulty index tabs, and achievement rank plates derived only from real values.
    const layer = await openPage('maimai-layer', 1440, 900);
    await resetPage(layer);
    mode = 'normal';
    await typeAndSend(layer, '舞萌视觉层：真实成绩表');
    await waitFinished(layer);
    const realTable = await layer.evaluate(() => {
      const log = document.querySelector('#log'); const table = document.querySelector('.bubble table.md');
      const brand = document.querySelector('.brand'); const brandTitle = brand.querySelector('h1'); const actions = document.querySelector('.actions');
      const rows = [...table.querySelectorAll('tbody tr')].map(r => ({
        diff: r.querySelector('td.has-diff')?.className || null,
        rank: r.querySelector('.rankStamp')?.textContent || null,
        top: !!r.querySelector('.rankStamp.is-top')
      }));
      log.scrollTop += table.getBoundingClientRect().top - log.getBoundingClientRect().top - 18;
      return {
        brandGraphics: brand.querySelectorAll('svg,img,.logo,.railEmblem,.ringKey').length,
        brandChildren: brand.children.length, brandText: brand.textContent.trim(),
        brandTitleCount: brand.querySelectorAll('h1').length, brandExtras: brand.querySelectorAll('p,small,span,img,svg,.brandKicker,.brandSub,.brandText').length,
        brandRect: brand.getBoundingClientRect().toJSON(), brandTitleRect: brandTitle.getBoundingClientRect().toJSON(), actionsRect: actions.getBoundingClientRect().toJSON(),
        newRect: document.querySelector('#btnNew').getBoundingClientRect().toJSON(), dockRect: document.querySelector('.inputWrap').getBoundingClientRect().toJSON(),
        statusDock: !!document.querySelector('#statusDock,.statusBar,.regionChip,#statusToggle'), suggestionHead: !!document.querySelector('.suggestionHead,.sugHint'),
        headerOverflow: document.querySelector('header.topbar').scrollWidth > document.querySelector('header.topbar').clientWidth,
        rows, topStamps: rows.filter(r => r.top), rankCount: table.querySelectorAll('.rankStamp').length,
        diffCount: table.querySelectorAll('td.has-diff').length,
        tableOverflow: table.scrollWidth > log.clientWidth || document.documentElement.scrollWidth > innerWidth,
        errorText: document.querySelector('.errTitle')?.textContent || null
      };
    });
    check('13 左上角仅保留 Milk 标题、无状态卡与多余小字，操作区与输入坞上下沿对齐', realTable.brandGraphics === 0 && realTable.brandChildren === 1 && realTable.brandTitleCount === 1 && realTable.brandExtras === 0 && realTable.brandText === 'Milk' && Math.abs(realTable.brandTitleRect.left - 26) < 0.5 && Math.abs(realTable.brandRect.left - 22) < 0.5 && realTable.brandRect.bottom <= realTable.newRect.top && realTable.actionsRect.bottom <= 900 && Math.abs(realTable.newRect.top - realTable.dockRect.top) < 0.75 && Math.abs(realTable.actionsRect.bottom - realTable.dockRect.bottom) < 0.75 && realTable.statusDock === false && realTable.suggestionHead === false && realTable.headerOverflow === false, { graphics: realTable.brandGraphics, children: realTable.brandChildren, h1: realTable.brandTitleCount, extras: realTable.brandExtras, text: realTable.brandText, brandLeft: realTable.brandRect.left, titleLeft: realTable.brandTitleRect.left, headerOverflow: realTable.headerOverflow, brandBottom: realTable.brandRect.bottom, newTop: realTable.newRect.top, actionsBottom: realTable.actionsRect.bottom, dockTop: realTable.dockRect.top, dockBottom: realTable.dockRect.bottom, statusDock: realTable.statusDock, suggestionHead: realTable.suggestionHead });
    equal('13 真实成绩行：难度签与达成率章正确派生', realTable.rows, [
      { diff: 'has-diff diff-master', rank: 'SSS', top: true },
      { diff: 'has-diff diff-expert', rank: null, top: false },
      { diff: 'has-diff diff-master', rank: 'SS+', top: false }
    ]);
    check('13 真实表无溢出或错误块，超出现实区间的 102.5% 不盖章', realTable.rankCount === 2 && realTable.diffCount === 3 && realTable.tableOverflow === false && realTable.errorText === null, { rankCount: realTable.rankCount, diffCount: realTable.diffCount, tableOverflow: realTable.tableOverflow, error: realTable.errorText });
    await sleep(100);
    await layer.screenshot({ path: path.join(OUT, 'maimai-1440x900-table-light.png') });
    await layer.click('#btnTheme');
    await sleep(220);
    await layer.screenshot({ path: path.join(OUT, 'maimai-1440x900-table-dark.png') });
    const darkMotif = await layer.evaluate(() => {
      const table = document.querySelector('.bubble table.md'); const rgb = s => (s.match(/\d+/g) || []).slice(0, 3).map(Number);
      const lum = c => { const v = c.map(x => { x /= 255; return x <= 0.04045 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); }); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
      const cr = (a, b) => { const x = lum(rgb(a)), y = lum(rgb(b)); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
      const bgOf = el => { for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (c && c !== 'rgba(0, 0, 0, 0)' && c !== 'transparent') return c; } return 'rgb(255, 255, 255)'; };
      const stamps = [...table.querySelectorAll('.rankStamp')].map(e => { const fg = getComputedStyle(e).color, bg = bgOf(e); return { text: e.textContent, top: e.classList.contains('is-top'), fg, bg, contrast: cr(fg, bg), title: e.title }; });
      return { theme: document.documentElement.getAttribute('data-theme') || document.body.getAttribute('data-theme'), stamps, minContrast: Math.min(...stamps.map(s => s.contrast)), brandGraphics: document.querySelectorAll('header.topbar .brand svg,header.topbar .brand img,header.topbar .logo,header.topbar .railEmblem').length, tableOverflow: table.scrollWidth > document.querySelector('#log').clientWidth || document.documentElement.scrollWidth > innerWidth };
    });
    check('13 暗色下文字刊头保持无装饰、徽标可读且无横向溢出', darkMotif.theme === 'dark' && darkMotif.minContrast >= 4.5 && darkMotif.tableOverflow === false && darkMotif.brandGraphics === 0 && darkMotif.stamps.length === 2 && darkMotif.stamps.every(s => /达成率 .* 对应评级/.test(s.title)), darkMotif);
    await layer.close();

    const edge = await openPage('maimai-edge', 1440, 900);
    await resetPage(edge);
    mode = 'maimai';
    await typeAndSend(edge, '评级边界与负例');
    await waitFinished(edge);
    const boundary = await edge.evaluate(() => {
      const tables = [...document.querySelectorAll('.bubble table.md')];
      const map = t => [...t.querySelectorAll('tbody tr')].map(r => ({
        rank: r.querySelector('.rankStamp')?.textContent || null,
        top: !!r.querySelector('.rankStamp.is-top'),
        diff: [...r.querySelectorAll('td')].map(c => [...c.classList].find(n => n.startsWith('diff-')) || null).filter(Boolean)
      }));
      const colors = {};
      for (const td of tables[0].querySelectorAll('td.has-diff')) {
        const cls = [...td.classList].find(n => n.startsWith('diff-'));
        colors[cls] = getComputedStyle(td.querySelector('.cellValue')).backgroundColor;
      }
      const log = document.querySelector('#log'); const table = tables[0];
      log.scrollTop += table.getBoundingClientRect().top - log.getBoundingClientRect().top - 18;
      return {
        rows: map(tables[0]), negatives: map(tables[1]),
        negativeDecorations: tables[1].querySelectorAll('.has-diff,.rankStamp').length,
        paragraphDecorations: [...document.querySelectorAll('.bubble .rankStamp,.bubble .has-diff')].filter(e => !tables[0].contains(e)).length,
        plainTextStillIntact: document.querySelector('.msg.bot .bubble').innerText.includes('MASTER 和 100.5%') && tables[1].querySelector('td:nth-child(2) .cellValue').textContent === 'MASTER',
        colors, rankCount: tables[0].querySelectorAll('.rankStamp').length, diffCount: tables[0].querySelectorAll('td.has-diff').length,
        docWidth: document.documentElement.scrollWidth, viewportWidth: innerWidth, logWidth: log.clientWidth, tableWidth: table.scrollWidth, errorText: document.querySelector('.errTitle')?.textContent || null
      };
    });
    equal('13 全部评级阈值：14 行正确盖章、两行边界不盖章', boundary.rows.map(r => r.rank), ['C', 'B', 'BB', 'BBB', 'A', 'AA', 'AAA', 'S', 'S+', 'SS', 'SS+', 'SSS', 'SSS+', 'SSS', null, null]);
    equal('13 SSS/SSS+ 为实底章，其余为描边章', boundary.rows.map(r => r.top), [false, false, false, false, false, false, false, false, false, false, false, true, true, true, false, false]);
    equal('13 五档难度色只落在真实难度值上', [...new Set(boundary.rows.flatMap(r => r.diff))].sort(), ['diff-advanced', 'diff-basic', 'diff-expert', 'diff-master', 'diff-remaster']);
    check('13 五档索引色与口径一致', boundary.colors['diff-basic'] === 'rgb(111, 212, 61)' && boundary.colors['diff-advanced'] === 'rgb(248, 183, 9)' && boundary.colors['diff-expert'] === 'rgb(255, 129, 141)' && boundary.colors['diff-master'] === 'rgb(159, 81, 220)' && boundary.colors['diff-remaster'] === 'rgb(255, 255, 255)', boundary.colors);
    check('13 非难度/达成率列、说明文字、超出范围值不被装饰', boundary.negativeDecorations === 0 && boundary.paragraphDecorations === 0 && boundary.negatives.every(r => r.rank === null && r.diff.length === 0) && boundary.plainTextStillIntact, { negativeDecorations: boundary.negativeDecorations, paragraphDecorations: boundary.paragraphDecorations, negatives: boundary.negatives });
    check('13 边界样例桌面无溢出且完整完成', boundary.rankCount === 14 && boundary.diffCount === 16 && boundary.docWidth <= boundary.viewportWidth && boundary.tableWidth <= boundary.logWidth && boundary.errorText === null, { rankCount: boundary.rankCount, diffCount: boundary.diffCount, docWidth: boundary.docWidth, viewportWidth: boundary.viewportWidth, logWidth: boundary.logWidth, tableWidth: boundary.tableWidth, error: boundary.errorText });
    await sleep(80);
    await edge.screenshot({ path: path.join(OUT, 'maimai-1440x900-edge-light.png') });
    await edge.close();

    const small = await openPage('maimai-mobile', 390, 844);
    await resetPage(small);
    mode = 'normal';
    await typeAndSend(small, '手机核对成绩徽标');
    await waitFinished(small);
    await sleep(120);
    const mobileMaimai = await small.evaluate(() => {
      const log = document.querySelector('#log'); const table = document.querySelector('.bubble table.md');
      log.scrollTop += table.getBoundingClientRect().top - log.getBoundingClientRect().top - 8;
      const stamps = [...table.querySelectorAll('.rankStamp')].map(e => { const r = e.getBoundingClientRect(); return { text: e.textContent, fontSize: getComputedStyle(e).fontSize, width: r.width, right: r.right }; });
      const overflow = [...document.querySelectorAll('.bubble *')].filter(e => { const r = e.getBoundingClientRect(); const c = getComputedStyle(e); return c.display !== 'none' && c.visibility !== 'hidden' && r.width > 0 && r.height > 0 && (r.right > innerWidth + 0.75 || r.left < -0.75); }).map(e => e.className || e.tagName).slice(0, 10);
      const brand = document.querySelector('.brand');
      return { brandGraphics: document.querySelectorAll('header.topbar .brand svg,header.topbar .brand img,header.topbar .logo,header.topbar .railEmblem').length, brandTitle: brand?.textContent.trim(), brandExtras: brand?.querySelectorAll('p,small,span,img,svg,.brandKicker,.brandSub,.brandText').length, brandLeft: brand?.getBoundingClientRect().left, stamps, overflow, docWidth: document.documentElement.scrollWidth, bodyWidth: document.body.scrollWidth, tableWidth: table.getBoundingClientRect().width, logWidth: log.clientWidth, rankBg: getComputedStyle(stamps.length ? table.querySelector('.rankStamp') : table).color };
    });
    check('13 390 宽仅 Milk 标题且无其他左上角内容，真实表格徽标完整无溢出', mobileMaimai.brandGraphics === 0 && mobileMaimai.brandExtras === 0 && mobileMaimai.brandTitle === 'Milk' && Math.abs(mobileMaimai.brandLeft - 18) < 0.5 && mobileMaimai.stamps.length === 2 && mobileMaimai.overflow.length === 0 && mobileMaimai.docWidth <= 390 && mobileMaimai.bodyWidth <= 390, mobileMaimai);
    await sleep(120);
    await small.screenshot({ path: path.join(OUT, 'maimai-390x844-table.png') });
    // Refresh must rebuild identical derived decorations without new requests.
    const beforeMaimaiReload = evidence.server.streams.length;
    await small.reload({ waitUntil: 'domcontentloaded' });
    await small.waitForFunction(() => !!document.querySelector('#messages .msg.bot .finishHint'), { timeout: 8000 });
    const restoredMaimai = await small.evaluate(() => ({ stamps: [...document.querySelectorAll('.bubble table.md .rankStamp')].map(e => e.textContent), diffs: document.querySelectorAll('.bubble table.md td.has-diff').length, rows: document.querySelectorAll('.bubble table.md tbody tr').length }));
    check('13 刷新后徽标从原始成绩重建、不重复请求', evidence.server.streams.length === beforeMaimaiReload && restoredMaimai.stamps.join(',') === 'SSS,SS+' && restoredMaimai.diffs === 3 && restoredMaimai.rows === 3, { ...restoredMaimai, streamsAdded: evidence.server.streams.length - beforeMaimaiReload });
    const smallLogs = consoleByPage.get('maimai-mobile');
    check('13 舞萌视觉层无未捕获异常', ['maimai-layer', 'maimai-edge', 'maimai-mobile'].every(k => (consoleByPage.get(k)?.pageErrors || []).length === 0 && (consoleByPage.get(k)?.consoleErrors || []).length === 0), { layer: consoleByPage.get('maimai-layer'), edge: consoleByPage.get('maimai-edge'), mobile: smallLogs });
    await small.close();
    mode = 'normal';
  } catch (e) {
    record('QA HARNESS', false, String(e && e.stack || e));
  } finally {
    try { if (page && !page.isClosed()) await page.close(); } catch (_) {}
    try { await browser.close(); } catch (_) {}
    await new Promise(resolve => { server.closeAllConnections?.(); server.close(() => resolve()); });
    evidence.finishedAt = new Date().toISOString();
    try { evidence.targetHashAfter = hashFile(); } catch (e) { evidence.targetHashAfter = String(e); }
    evidence.passed = results.filter(r => r.ok).length;
    evidence.failed = results.filter(r => !r.ok).length;
    fs.writeFileSync(path.join(OUT, 'qa-report.json'), JSON.stringify(evidence, null, 2), 'utf8');
    console.log('\nRESULT ' + evidence.passed + '/' + results.length + ' checks passed; failed=' + evidence.failed + '; hashUnchanged=' + (evidence.targetHashBefore === evidence.targetHashAfter));
    process.exitCode = evidence.failed ? 1 : 0;
  }
})();
