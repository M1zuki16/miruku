#!/usr/bin/env node
/**
 * 网页端无头浏览器回归（可选开发检查，不参与 pytest，不需要模型与数据库）。
 *
 * 用法：
 *   set NODE_PATH=<包含 puppeteer-core 的 node_modules>
 *   set CHROME_PATH=<Chrome 或 Edge 可执行文件>
 *   node scripts/webui_check.cjs [--shots <目录>]
 *
 * 脚本自带一个只监听 127.0.0.1 随机端口的桩服务：静态返回仓库里的
 * miruku/api/static/index.html，按输入文本返回不同的 SSE 剧本。
 * 它检查的是浏览器里真实发生的渲染、动画、重试与容错，不是源码字符串。
 */
'use strict';

const http = require('http');
const fs = require('fs');
const path = require('path');

let puppeteer;
try {
  puppeteer = require('puppeteer-core');
} catch (e) {
  console.error('找不到 puppeteer-core：把含它的 node_modules 加进 NODE_PATH 再运行。');
  process.exit(2);
}

const ROOT = path.resolve(__dirname, '..');
const INDEX = path.join(ROOT, 'miruku', 'api', 'static', 'index.html');
const shotDirArg = process.argv.indexOf('--shots');
const SHOTS = shotDirArg > -1 ? path.resolve(process.argv[shotDirArg + 1]) : '';

function findBrowser() {
  const candidates = [
    process.env.CHROME_PATH,
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  ].filter(Boolean);
  const hit = candidates.find(p => fs.existsSync(p));
  if (!hit) {
    console.error('找不到 Chrome/Edge，可用 CHROME_PATH 指定可执行文件。');
    process.exit(2);
  }
  return hit;
}

const sleep = ms => new Promise(r => setTimeout(r, ms));
const sse = (event, data) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
const calls = new Map();

function stubHandler(req, res) {
  const url = new URL(req.url, 'http://127.0.0.1');
  if (req.method === 'GET' && (url.pathname === '/' || url.pathname === '/index.html')) {
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' });
    fs.createReadStream(INDEX).pipe(res);
    return;
  }
  if (req.method === 'GET' && url.pathname === '/favicon.ico') { res.writeHead(204); res.end(); return; }
  const json = (body) => { res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' }); res.end(JSON.stringify(body)); };
  if (req.method === 'GET' && url.pathname === '/health') {
    return json({ ok: true, model: 'stub-model', llm_key_present: false, llm_last_error: null, mock: true,
      app_version: '1.0.0', songs: 1, sheets: 1 });
  }
  if (req.method === 'GET' && url.pathname === '/version') {
    return json({ app_version: '1.0.0', region_version: 'CN-test', data_version: 'test', data_snapshot: '2026-12-04' });
  }
  if (req.method === 'POST' && url.pathname === '/session/reset') return json({ ok: true });
  if (req.method === 'POST' && url.pathname === '/chat/stream') {
    let raw = '';
    req.setEncoding('utf8');
    req.on('data', chunk => { raw += chunk; });
    req.on('end', async () => {
      let message = '';
      try { message = JSON.parse(raw).message; } catch (_) {}
      const n = (calls.get(message) || 0) + 1;
      calls.set(message, n);
      res.writeHead(200, {
        'Content-Type': 'text/event-stream; charset=utf-8',
        'Cache-Control': 'no-store',
        'X-Accel-Buffering': 'no',
      });
      const send = (event, data) => { if (!res.writableEnded) res.write(sse(event, data)); };
      const finish = () => { if (!res.writableEnded) res.end(); };
      if (message === 'multi') {
        send('message', { text: '第一段，' });
        await sleep(160);
        send('message', { text: '第一段，第二段。' });
        await sleep(160);
        send('done', { steps: 1, stop_reason: 'assistant' });
        return finish();
      }
      if (message === 'markdown') {
        send('message', { text: '链接 [文档](https://example.com/?a=1&b=2)，行内 `a**b**c`，**粗体**，*斜体*，[坏链接](javascript:alert(1))，<img src=x onerror=alert(1)>。' });
        send('done', { steps: 1, stop_reason: 'assistant' });
        return finish();
      }
      if (message === 'incomplete') {
        send('message', { text: '半截回答，' });
        return finish();
      }
      if (message === 'empty') {
        send('done', { steps: 1, stop_reason: 'assistant' });
        return finish();
      }
      if (message === 'deny') {
        send('error', { code: 'auth', hint: '模型 Key 没通过验证，请检查配置。', retryable: false });
        return finish();
      }
      if (message === 'retry' && n === 1) {
        send('error', { code: 'rate_limit', hint: '稍后再试。', retryable: true });
        return finish();
      }
      if (message === 'retry') {
        send('message', { text: '重试成功。' });
        send('done', { steps: 1, stop_reason: 'assistant' });
        return finish();
      }
      send('message', { text: '正常：' + message });
      send('done', { steps: 1, stop_reason: 'assistant' });
      return finish();
    });
    return;
  }
  res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
  res.end('not found');
}

async function openPage(browser, base, opts = {}) {
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 800, deviceScaleFactor: 1 });
  const errors = [];
  page.on('pageerror', e => errors.push('pageerror: ' + e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
  if (opts.reducedMotion) {
    await page.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'reduce' }]);
  } else if (opts.noMotionPref === false) {
    // 留空：使用浏览器默认。
  } else {
    await page.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'no-preference' }]);
  }
  if (opts.blockStorage) {
    await page.evaluateOnNewDocument(() => {
      const boom = () => { throw new DOMException('storage blocked for test', 'SecurityError'); };
      Storage.prototype.getItem = boom;
      Storage.prototype.setItem = boom;
      Storage.prototype.removeItem = boom;
    });
  }
  await page.goto(base + '/', { waitUntil: 'domcontentloaded' });
  return { page, errors };
}

async function send(page, text) {
  await page.waitForSelector('#input:not([disabled])');
  await page.focus('#input');
  await page.type('#input', text, { delay: 0 });
  await page.waitForFunction(() => !document.querySelector('#send').disabled);
  await page.click('#send');
}

async function bubbleText(page) {
  return page.$eval('.msg.bot .bubble', el => el.textContent);
}

const results = [];
function check(name, ok, detail) {
  results.push({ name, ok: !!ok, detail: detail == null ? '' : String(detail) });
  console.log((ok ? 'PASS ' : 'FAIL ') + name + (detail ? ' — ' + detail : ''));
}

(async () => {
  const server = http.createServer(stubHandler);
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const base = 'http://127.0.0.1:' + server.address().port;
  const browser = await puppeteer.launch({
    executablePath: findBrowser(),
    headless: true,
    args: ['--no-sandbox', '--disable-gpu', '--font-render-hinting=none'],
  });
  try {
    // 1) 首屏状态 + 普通动画下的多段正文
    {
      const { page, errors } = await openPage(browser, base);
      await page.waitForFunction(() => document.querySelector('#mockToggle')?.checked === true && !document.querySelector('#input').disabled, { timeout: 8000 });
      const status = await page.evaluate(() => ({
        statusDock: !!document.querySelector('#statusDock'),
        statusChips: document.querySelectorAll('[id^="chip"]').length,
        factLabels: [...document.querySelectorAll('#statusFacts dt')].map(e => e.textContent.trim()).join('|'),
        factValues: [...document.querySelectorAll('#statusFacts dd')].map(e => e.textContent.trim()),
        factDecorations: document.querySelectorAll('#statusFacts .dot,#statusFacts svg,#statusFacts img,#statusFacts canvas').length,
        factBox: [...document.querySelectorAll('#statusFacts .fact')].map(f => getComputedStyle(f).backgroundColor + '/' + getComputedStyle(f).borderTopWidth + '/' + getComputedStyle(f).boxShadow),
        suggestionHead: !!document.querySelector('.suggestionHead'),
        suggestions: document.querySelectorAll('#suggestions button').length,
        mockChecked: document.querySelector('#mockToggle').checked,
        footMock: document.querySelector('#sessionHint')?.textContent.trim(),
        regionInSettings: !!document.querySelector('#settings #selRegion'),
        brand: document.querySelector('.brand h1')?.textContent,
      }));
      check('首屏五项关键事实以无装饰信息恢复、无旧状态卡，Mock 同步到设置开关并在脚注明示，地区选择在设置内',
        status.statusDock === false && status.statusChips === 0 && status.factLabels === '服务|模型|数据|版本|地区' && status.factValues.join('|') === '在线|stub-model|1 曲 / 1 谱|v1.0.0|国服' && status.factDecorations === 0 && status.factBox.every(x => x === 'rgba(0, 0, 0, 0)/0px/none') && status.suggestionHead === false && status.suggestions === 5 && status.mockChecked === true && status.footMock === 'Mock 离线演示 · 回答为固定文案，不调用模型' && status.regionInSettings === true && status.brand === 'Milk', JSON.stringify(status));
      if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, 'ui-home.png') }); }
      await send(page, 'multi');
      await page.waitForSelector('.msg.bot .act', { timeout: 6000 });
      await sleep(250);
      const text = await bubbleText(page);
      check('普通动画显示完整多段正文', text === '第一段，第二段。', text);
      check('普通模式无控制台错误', errors.length === 0, errors.join(' | '));
      await page.close();
    }

    // 2) 减少动态效果时，多次 message 事件也必须显示最终全文
    {
      const { page, errors } = await openPage(browser, base, { reducedMotion: true });
      await send(page, 'multi');
      await page.waitForSelector('.msg.bot .act', { timeout: 6000 });
      await sleep(600);
      const text = await bubbleText(page);
      check('prefers-reduced-motion 下多次 message 显示最终全文', text === '第一段，第二段。', JSON.stringify(text));
      check('减少动效模式无控制台错误', errors.length === 0, errors.join(' | '));
      await page.close();
    }

    // 3) 行内 Markdown 渲染：& 链接、代码里的星号、HTML 注入、危险协议
    {
      const { page, errors } = await openPage(browser, base);
      await send(page, 'markdown');
      await page.waitForSelector('.msg.bot .act', { timeout: 6000 });
      const got = await page.evaluate(() => {
        const b = document.querySelector('.msg.bot .bubble');
        const a = [...b.querySelectorAll('a')];
        const code = b.querySelector('code');
        return {
          anchors: a.map(x => ({ text: x.textContent, href: x.getAttribute('href'), target: x.getAttribute('target'), rel: x.getAttribute('rel') })),
          codeText: code ? code.textContent : null,
          codeHasBold: !!(code && code.querySelector('b')),
          bold: [...b.querySelectorAll('b')].map(x => x.textContent),
          italic: [...b.querySelectorAll('i')].map(x => x.textContent),
          imgs: b.querySelectorAll('img').length,
          text: b.textContent,
        };
      });
      const a = got.anchors[0] || {};
      check('链接查询参数 & 不再二次转义', got.anchors.length === 1 && a.href === 'https://example.com/?a=1&b=2' && a.text === '文档' && a.target === '_blank' && a.rel === 'noopener noreferrer', JSON.stringify(got.anchors));
      check('行内代码保持字面量，不被当成粗体', got.codeText === 'a**b**c' && got.codeHasBold === false, JSON.stringify({ codeText: got.codeText, codeHasBold: got.codeHasBold }));
      check('粗体/斜体正常', got.bold.includes('粗体') && got.italic.includes('斜体'), JSON.stringify({ bold: got.bold, italic: got.italic }));
      check('原始 HTML 与 javascript: 链接不生效', got.imgs === 0 && got.text.includes('<img src=x onerror=alert(1)>') && got.text.includes('坏链接'), got.text);
      if (SHOTS) await page.screenshot({ path: path.join(SHOTS, 'ui-markdown.png') });
      check('Markdown 场景无控制台错误', errors.length === 0, errors.join(' | '));
      await page.close();
    }

    // 4) 没有 done 的流：保留正文并标注可能不完整
    {
      const { page, errors } = await openPage(browser, base);
      await send(page, 'incomplete');
      await page.waitForSelector('.msg.bot .err', { timeout: 6000 });
      await sleep(100);
      const got = await page.evaluate(() => ({
        text: document.querySelector('.msg.bot .bubble').textContent,
        err: document.querySelector('.msg.bot .err').textContent,
        copy: !!document.querySelector('.msg.bot .act'),
      }));
      check('提前断流保留已收到的正文并标注可能不完整', got.text.includes('半截回答') && got.err.includes('没有收到结束标记') && got.err.includes('回答可能只传了一半') && got.err.includes('建议重试这条') && got.copy, JSON.stringify(got));
      check('断流场景无控制台错误', errors.length === 0, errors.join(' | '));
      await page.close();
    }

    // 5) done 但没有正文：显示自然措辞的占位，而不是空白气泡
    {
      const { page, errors } = await openPage(browser, base);
      await send(page, 'empty');
      await page.waitForFunction(() => {
        const b = document.querySelector('.msg.bot .bubble');
        return b && !b.classList.contains('typing') && b.textContent.includes('（没有返回内容）');
      }, { timeout: 6000 });
      const text = await bubbleText(page);
      check('空回答提示“（没有返回内容）”', text === '（没有返回内容）', JSON.stringify(text));
      check('空回答场景无控制台错误', errors.length === 0, errors.join(' | '));
      await page.close();
    }

    // 6) 不可重试的错误（auth）：新标题、无重试按钮
    {
      const { page, errors } = await openPage(browser, base);
      await send(page, 'deny');
      await page.waitForSelector('.msg.bot .errTitle', { timeout: 6000 });
      const got = await page.evaluate(() => ({
        title: document.querySelector('.msg.bot .errTitle').textContent,
        err: document.querySelector('.msg.bot .err').textContent,
        retry: document.querySelectorAll('.msg.bot .retry').length,
      }));
      check('auth 错误显示新标题且不给重试', got.title === '模型 Key 没通过验证' && got.err.includes('模型 Key 没通过验证，请检查配置。') && got.retry === 0, JSON.stringify(got));
      check('auth 错误场景无控制台错误', errors.length === 0, errors.join(' | '));
      await page.close();
    }

    // 7) 可重试的限流错误：点击重试不重复插入用户气泡，第二次成功
    {
      const { page, errors } = await openPage(browser, base);
      calls.delete('retry');
      await send(page, 'retry');
      await page.waitForSelector('.msg.bot .retry', { timeout: 6000 });
      const first = await page.evaluate(() => ({
        title: document.querySelector('.msg.bot .errTitle').textContent,
        err: document.querySelector('.msg.bot .err').textContent,
        users: document.querySelectorAll('.msg.user').length,
      }));
      await page.click('.msg.bot .retry');
      await page.waitForSelector('.msg.bot .act', { timeout: 6000 });
      await sleep(200);
      const second = await page.evaluate(() => ({
        botText: document.querySelector('.msg.bot .bubble').textContent,
        users: document.querySelectorAll('.msg.user').length,
        bots: document.querySelectorAll('.msg.bot').length,
        retryLeft: document.querySelectorAll('.msg.bot .retry').length,
      }));
      check('限流错误先显示可重试标题', first.title === '请求太频繁，被限流了' && first.err.includes('稍后再试') && first.users === 1 && first.err.includes('重试这条'), JSON.stringify(first));
      check('点击重试复用用户气泡并成功', second.botText === '重试成功。' && second.users === 1 && second.bots === 1 && second.retryLeft === 0 && calls.get('retry') === 2, JSON.stringify({ ...second, calls: calls.get('retry') }));
      check('重试场景无控制台错误', errors.length === 0, errors.join(' | '));
      await page.close();
    }

    // 8) 浏览器禁用存储：页面仍能加载、轮询状态并完成问答
    {
      const { page, errors } = await openPage(browser, base, { blockStorage: true });
      let okStatus = true;
      try {
        await page.waitForFunction(() => document.querySelector('#mockToggle')?.checked === true && !document.querySelector('#input').disabled, { timeout: 5000 });
      } catch (_) { okStatus = false; }
      let text = '';
      if (okStatus) {
        await send(page, 'echo');
        await page.waitForSelector('.msg.bot .act', { timeout: 6000 });
        await sleep(150);
        text = await bubbleText(page);
      }
      const storageErrors = errors.filter(x => /storage blocked|SecurityError/i.test(x));
      check('存储不可用时页面不崩溃且仍可对话', okStatus && text === '正常：echo', JSON.stringify({ okStatus, text, errors }));
      check('存储不可用不产生未捕获错误', storageErrors.length === 0, storageErrors.join(' | '));
      if (SHOTS) await page.screenshot({ path: path.join(SHOTS, 'ui-storage-blocked.png') });
      await page.close();
    }
  } finally {
    await browser.close();
    await new Promise(resolve => server.close(resolve));
  }

  const failed = results.filter(r => !r.ok);
  console.log(`\nRESULT ${results.length - failed.length}/${results.length} passed`);
  process.exit(failed.length ? 1 : 0);
})().catch(err => {
  console.error(err && err.stack || err);
  process.exit(1);
});
