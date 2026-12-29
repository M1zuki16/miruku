'use strict';
// 对正在运行的真实服务做一次全新浏览器检查；不 mock 接口，不改文件。
// 用法：NODE_PATH=<puppeteer-core 所在 node_modules> node scripts/live_8000_check.cjs
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const puppeteer = require('puppeteer-core');

const ROOT = path.resolve(__dirname, '..');
const TARGET = path.join(ROOT, 'miruku', 'api', 'static', 'index.html');
const URL = process.env.MIRUKU_URL || 'http://127.0.0.1:8000/';
const OUT = process.env.MIRUKU_LIVE_OUT || path.join(ROOT, 'reports', 'redesign-20261229', 'after-qa');
const EVIDENCE = process.env.MIRUKU_LIVE_EVIDENCE || path.join(ROOT, 'reports', 'redesign-20261229', 'evidence');
const EDGE = process.env.CHROME_PATH || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const EXPECT = '查定数、算 Rating、找练习曲、看情报。';
fs.mkdirSync(OUT, { recursive: true });
fs.mkdirSync(EVIDENCE, { recursive: true });
const sleep = ms => new Promise(r => setTimeout(r, ms));

(async () => {
  const report = { url: URL, checkedAt: new Date().toISOString(), disk: {}, browser: {}, checks: [] };
  const check = (name, ok, detail) => {
    report.checks.push({ name, ok: !!ok, detail });
    console.log((ok ? 'PASS ' : 'FAIL ') + name + ' — ' + JSON.stringify(detail));
  };
  const diskHtml = fs.readFileSync(TARGET, 'utf8');
  report.disk = {
    bytes: Buffer.byteLength(diskHtml),
    sha256: crypto.createHash('sha256').update(diskHtml).digest('hex'),
    mtime: fs.statSync(TARGET).mtime.toISOString(),
    heroLead: (diskHtml.match(/<h2 class="heroLead">([^<]+)<\/h2>/) || [])[1] || null,
  };
  let browser;
  try {
    browser = await puppeteer.launch({
      executablePath: EDGE,
      headless: true,
      args: ['--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage', '--force-device-scale-factor=1'],
    });
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(String(e)));
    await page.setViewport({ width: 1440, height: 900, deviceScaleFactor: 1 });
    await page.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: 'dark' }]);
    const response = await page.goto(URL, { waitUntil: 'networkidle0', timeout: 30000 });
    await page.waitForSelector('.heroLead', { timeout: 10000 });
    await sleep(400);
    const headers = response.headers();
    const served = await response.text();
    report.served = { status: response.status(), bytes: Buffer.byteLength(served), sha256: crypto.createHash('sha256').update(served).digest('hex'), hasWideSync: served.includes('function syncWideTables') };
    report.response = { status: response.status(), cacheControl: headers['cache-control'] || null, pragma: headers['pragma'] || null };
    const rendered = await page.evaluate(() => {
      const lead = document.querySelector('.heroLead');
      const sub = document.querySelector('.heroSub');
      const suggestions = [...document.querySelectorAll('[data-q]')].filter(el => el.offsetParent !== null);
      const panel = getComputedStyle(document.querySelector('#suggestions'));
      const style = getComputedStyle(document.body);
      const r = el => { const b = el.getBoundingClientRect(); return { top: b.top, bottom: b.bottom, left: b.left, right: b.right }; };
      return {
        heroLead: lead ? lead.textContent.trim() : null,
        heroSub: sub ? sub.textContent.trim() : null,
        heroFont: lead ? getComputedStyle(lead).fontSize : null,
        suggestionCount: suggestions.length,
        title: document.title,
        overflowX: document.documentElement.scrollWidth - window.innerWidth,
        bodyBg: style.backgroundColor,
        bodyColor: style.color,
        brandText: ((document.querySelector('.brand') || {}).textContent || '').trim() || null,
        polish: { panelGap: panel.gap, panelMarginTop: panel.marginTop, panelRadius: panel.borderRadius, panelOverflow: panel.overflow },
        cleanup: {
          removedStatusNodes: document.querySelectorAll('#statusDock,#statusToggle,[id^="chip"]').length,
          removedHintNodes: document.querySelectorAll('.suggestionHead,.sugTitle,.sugHint').length,
          regionInSettings: !!document.querySelector('#settings #selRegion'),
          facts: [...document.querySelectorAll('#statusFacts .fact')].map(f => { const dd = f.querySelector('dd'), cs = getComputedStyle(f); return { label: f.querySelector('dt').textContent.trim(), value: dd.textContent.trim(), bg: cs.backgroundColor, border: cs.borderTopWidth, shadow: cs.boxShadow, decoration: f.querySelectorAll('.dot,svg,img,canvas').length, clipped: dd.scrollWidth > dd.clientWidth + 1 }; }),
          newChat: r(document.querySelector('#btnNew')), themeBtn: r(document.querySelector('#btnTheme')), inputWrap: r(document.querySelector('.inputWrap'))
        },
      };
    });
    report.browser = { ...rendered, errors };
    const lightShot = path.join(OUT, 'live-8000-home-light.png');
    await page.screenshot({ path: lightShot });
    await page.click('#btnTheme');
    await page.waitForFunction(() => document.documentElement.dataset.theme === 'dark', { timeout: 3000 });
    await sleep(350);
    const darkState = await page.evaluate(() => ({
      theme: document.documentElement.dataset.theme,
      heroLead: document.querySelector('.heroLead').textContent.trim(),
      bodyBg: getComputedStyle(document.body).backgroundColor,
    }));
    report.darkState = darkState;
    const darkShot = path.join(OUT, 'live-8000-home-dark.png');
    await page.screenshot({ path: darkShot });
    report.screenshots = [
      { path: lightShot, bytes: fs.statSync(lightShot).size },
      { path: darkShot, bytes: fs.statSync(darkShot).size },
    ];
    check('真实服务 HTTP 200', response.status() === 200, report.response);
    check('响应头禁止缓存', /no-store/i.test(headers['cache-control'] || ''), headers['cache-control'] || null);
    check('渲染后的主标题已回滚', rendered.heroLead === EXPECT, rendered.heroLead);
    check('副标题保留', rendered.heroSub === '把曲名、定数或现在的 Rating 告诉我。', rendered.heroSub);
    check('磁盘源码与渲染一致', report.disk.heroLead === EXPECT && rendered.heroLead === report.disk.heroLead, { disk: report.disk.heroLead, rendered: rendered.heroLead });
    check('真实服务返回的字节与磁盘精修版一致（非旧进程缓存）', report.served.sha256 === report.disk.sha256 && report.served.hasWideSync && report.served.bytes === report.disk.bytes, { disk: report.disk.sha256.slice(0, 12), served: report.served.sha256.slice(0, 12), bytes: report.served.bytes, hasWideSync: report.served.hasWideSync });
    check('精修版五条例句目录纸卡已真实渲染', rendered.suggestionCount === 5 && rendered.polish.panelGap === '0px' && rendered.polish.panelMarginTop === '16px' && rendered.polish.panelRadius === '18px' && rendered.polish.panelOverflow === 'hidden', rendered.polish);
    const c = rendered.cleanup;
    const expectedFacts = [['服务', '在线'], ['模型', 'deepseek-flash'], ['数据', '1817 曲 / 7455 谱'], ['版本', 'v1.0.0'], ['地区', '国服']];
    const factsOk = c.facts.length === 5 && expectedFacts.every(([label, value], i) => c.facts[i].label === label && c.facts[i].value === value && c.facts[i].bg === 'rgba(0, 0, 0, 0)' && c.facts[i].border === '0px' && c.facts[i].shadow === 'none' && c.facts[i].decoration === 0 && !c.facts[i].clipped);
    check('五项关键事实以无装饰信息恢复，旧状态卡与多余小字不回流，地区收纳在设置', factsOk && c.removedStatusNodes === 0 && c.removedHintNodes === 0 && c.regionInSettings === true, c);
    check('侧栏新对话/底部按钮与输入坞上下沿对齐', Math.abs(c.newChat.top - c.inputWrap.top) < 0.75 && Math.abs(c.themeBtn.bottom - c.inputWrap.bottom) < 0.75 && Math.abs(c.newChat.left - c.themeBtn.left) < 0.75, { newChat: c.newChat, themeBtn: c.themeBtn, inputWrap: c.inputWrap });
    check('五条真实建议仍可点', rendered.suggestionCount === 5, rendered.suggestionCount);
    check('Milk 品牌位不变', rendered.brandText === 'Milk', rendered.brandText);
    check('桌面无横向溢出', rendered.overflowX === 0, rendered.overflowX);
    check('无页面运行时错误', errors.length === 0, errors);
    check('暗色主题切换后仍是回滚标题', darkState.theme === 'dark' && darkState.heroLead === EXPECT, darkState);
    check('亮/暗截图均已生成', report.screenshots.every(s => fs.existsSync(s.path) && s.bytes > 20000), report.screenshots);
  } catch (err) {
    report.fatal = String(err && err.stack || err);
    check('运行完成', false, report.fatal);
  } finally {
    if (browser) await browser.close();
  }
  report.passed = report.checks.filter(c => c.ok).length;
  report.failed = report.checks.filter(c => !c.ok).length;
  fs.writeFileSync(path.join(EVIDENCE, 'live-8000-check.json'), JSON.stringify(report, null, 2));
  console.log(`RESULT ${report.passed}/${report.checks.length} passed, failed=${report.failed}`);
  process.exit(report.failed ? 1 : 0);
})().catch(err => { console.error(err); process.exit(1); });
