'use strict';
// QA-only: compose before/after comparison boards and a local gallery from real Edge PNGs.
// No product code is touched and no network or new packages are needed: Jimp + its bundled
// Open Sans bitmap font are taken from the local desktop profile when NODE_PATH is not set.
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const REPORTS = path.join(ROOT, 'reports', 'redesign-20261229');
const BEFORE_DIR = path.resolve(process.env.CMP_BASELINE || path.join(REPORTS, 'baseline-qa'));
const AFTER_DIR = path.resolve(process.env.CMP_AFTER || path.join(REPORTS, 'after-qa'));
const OUT = path.resolve(process.env.CMP_OUT || path.join(REPORTS, 'qa-parts'));
fs.mkdirSync(OUT, { recursive: true });

function loadLocalJimp() {
  try {
    return { jimp: require('jimp'), moduleDir: path.dirname(require.resolve('jimp')) };
  } catch (_primary) {
    const localModules = process.env.DSH_DESKTOP_NODE_MODULES || path.join(
      process.env.USERPROFILE || process.env.HOME || '',
      '.dsh', 'profiles', 'desktop', 'node_modules'
    );
    return {
      jimp: require(path.join(localModules, 'jimp')),
      moduleDir: path.join(localModules, 'jimp')
    };
  }
}

const { jimp, moduleDir } = loadLocalJimp();
const { Jimp, loadFont } = jimp;
const pluginDir = path.dirname(require.resolve('@jimp/plugin-print/package.json', {
  paths: [path.dirname(moduleDir)]
}));
const FONT_TITLE = path.join(pluginDir, 'dist/fonts/open-sans/open-sans-32-white/open-sans-32-white.fnt');
const FONT_SMALL = path.join(pluginDir, 'dist/fonts/open-sans/open-sans-16-white/open-sans-16-white.fnt');

const COL_INK = 0x0a1f3dff;
const COL_PAPER = 0xf2f1ecff;

// Deliberately paired by fixture/state, not by guessing from filenames: each "after" file
// below was produced by the same browser script / scenario as its baseline counterpart.
const PAIRS = [
  {
    id: 'conversation-code',
    title: 'Conversation - code block - 1280x800',
    before: 'desktop-final-state.png',
    after: 'desktop-final-state.png',
    colW: 720
  },
  {
    id: 'desktop-score-table-light',
    title: 'Desktop 1440x900 - score table - light',
    before: 'maimai-1440x900-table-light.png',
    after: 'maimai-1440x900-table-light.png',
    colW: 720
  },
  {
    id: 'desktop-score-table-dark',
    title: 'Desktop 1440x900 - score table and partial failure - dark',
    before: 'maimai-1440x900-table-dark.png',
    after: 'maimai-1440x900-table-dark.png',
    colW: 720
  },
  {
    id: 'desktop-boundary-light',
    title: 'Desktop 1440x900 - 13 rank thresholds - light',
    before: 'maimai-1440x900-edge-light.png',
    after: 'maimai-1440x900-edge-light.png',
    colW: 720
  },
  {
    id: 'mobile-score-table',
    title: 'Mobile 390x844 - score ledger',
    before: 'maimai-390x844-table.png',
    after: 'maimai-390x844-table.png',
    colW: 390
  },
  {
    id: 'mobile-home',
    title: 'Mobile 390x844 - mock home',
    before: 'mobile-390-mock-home.png',
    after: 'mobile-390-mock-home.png',
    colW: 390
  },
  {
    id: 'mobile-partial',
    title: 'Mobile 390x844 - partial failure',
    before: 'mobile-390-partial.png',
    after: 'mobile-390-partial.png',
    colW: 390
  },
  {
    id: 'mobile-restored',
    title: 'Mobile 390x844 - refresh restore',
    before: 'mobile-390-restored.png',
    after: 'mobile-390-restored.png',
    colW: 390
  }
];

const AFTER_ONLY = [
  ['Desktop 1440x900 · 首页 · 暗', 'design-desktop-1440-home-dark.png'],
  ['Desktop 1440x900 · 五条成绩账行 · 亮', 'design-desktop-1440-scores-light.png'],
  ['Desktop 1440x900 · 五条成绩账行 · 暗', 'design-desktop-1440-scores-dark.png'],
  ['Desktop 1440x900 · 完整回答（验算纸 + 代码）· 亮', 'design-desktop-1440-mixed-light.png'],
  ['Desktop 1440x900 · 完整回答（验算纸 + 代码）· 暗', 'design-desktop-1440-mixed-dark.png'],
  ['Desktop 1440x900 · 长曲名 + 未知八列表', 'design-desktop-1440-long-light.png'],
  ['Mobile 390x844 · 首页 · 暗', 'design-mobile-390-home-dark.png'],
  ['Mobile 390x844 · 五条成绩账行 · 亮', 'design-mobile-390-scores-light.png'],
  ['Mobile 390x844 · 部分失败原因链与重试', 'design-mobile-390-partial-error-light.png'],
  ['Mobile 390x844 · 刷新恢复', 'design-mobile-390-restored-light.png'],
  ['Mobile 390x844 · 设置 · 亮', 'design-mobile-390-settings-light.png'],
  ['Mobile 390x844 · 设置 · 暗', 'design-mobile-390-settings-dark.png'],
  ['Tablet 820x1000 · 成绩账页', 'design-tablet-820-scores-light.png'],
  ['Tablet 1024x900 · 成绩账页', 'design-tablet-1024-scores-light.png'],
  ['Mobile 390x844 · 长曲名成绩卡', 'design-mobile-390-long-light.png'],
  ['Mobile 390x844 · 未知八列表回退', 'design-mobile-390-multicol-light.png'],
  ['Mobile 390x844 · 长连续串与代码', 'design-mobile-390-long-code-light.png'],
  ['Desktop 1440x900 · prefers-reduced-motion 进行中', 'design-desktop-1440-reduced-motion.png'],
  ['Desktop 1440x900 · 未知八列表横滑到末列 · 亮', 'design-desktop-1440-long-wide-right-light.png']
];

function mustExist(dir, name) {
  const full = path.join(dir, name);
  if (!fs.existsSync(full)) throw new Error('Missing screenshot: ' + full);
  return full;
}

async function makeBoard(pair, titleFont, smallFont) {
  const beforePath = mustExist(BEFORE_DIR, pair.before);
  const afterPath = mustExist(AFTER_DIR, pair.after);
  const bImg = await Jimp.read(beforePath);
  const aImg = await Jimp.read(afterPath);
  const bOrig = { w: bImg.width, h: bImg.height };
  const aOrig = { w: aImg.width, h: aImg.height };
  const targetW = pair.colW;
  const targetH = Math.round(bImg.height * targetW / bImg.width);
  const aH = Math.round(aImg.height * targetW / aImg.width);
  bImg.resize({ w: targetW, h: targetH });
  aImg.resize({ w: targetW, h: aH });

  const M = 24, GAP = 20, HEADER = 112, TOP_PAD = 16, BOTTOM = 20;
  const boardW = M * 2 + targetW * 2 + GAP;
  const bodyH = Math.max(targetH, aH) + TOP_PAD + BOTTOM;
  const boardH = HEADER + bodyH;
  const board = new Jimp({ width: boardW, height: boardH, color: COL_PAPER });
  const bar = new Jimp({ width: boardW, height: HEADER, color: COL_INK });
  board.composite(bar, 0, 0);
  board.print({ font: titleFont, x: M, y: 8, text: pair.title });
  board.print({ font: smallFont, x: M, y: 46, text: 'LEFT  BEFORE / BASELINE-QA      RIGHT  AFTER / REDESIGN' });
  board.print({
    font: smallFont, x: M, y: 66,
    text: 'L: ' + pair.before + ' (' + bOrig.w + 'x' + bOrig.h + ')'
  });
  board.print({
    font: smallFont, x: M, y: 86,
    text: 'R: ' + pair.after + ' (' + aOrig.w + 'x' + aOrig.h + ')'
  });
  board.composite(bImg, M, HEADER + TOP_PAD);
  board.composite(aImg, M + targetW + GAP, HEADER + TOP_PAD);
  const outFile = path.join(OUT, 'compare-' + pair.id + '.png');
  const buf = await board.getBuffer('image/png');
  fs.writeFileSync(outFile, buf);

  // Content fingerprints described in the manifest let the QA reader see the exact inputs.
  const statB = fs.statSync(beforePath), statA = fs.statSync(afterPath);
  console.log('PAIR ' + pair.id + ' | before ' + bOrig.w + 'x' + bOrig.h + ' (' + statB.size + ' B) -> ' +
    targetW + 'x' + targetH + ' | after ' + aOrig.w + 'x' + aOrig.h + ' (' + statA.size + ' B) -> ' +
    targetW + 'x' + aH + ' | board ' + boardW + 'x' + boardH + ' (' + buf.length + ' B)');
  return {
    id: pair.id, title: pair.title,
    before: { file: 'baseline-qa/' + pair.before, width: bOrig.w, height: bOrig.h, bytes: statB.size },
    after: { file: 'after-qa/' + pair.after, width: aOrig.w, height: aOrig.h, bytes: statA.size },
    board: { file: 'qa-parts/compare-' + pair.id + '.png', width: boardW, height: boardH, bytes: buf.length }
  };
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
}

function buildHtml(manifest) {
  const boards = manifest.pairs.map(p => [
    '<section class="pair">',
    '<h2>' + esc(p.title) + '</h2>',
    '<a href="compare-' + esc(p.id) + '.png" target="_blank"><img src="compare-' + esc(p.id) + '.png" alt="' + esc(p.title) + ' before/after" width="' + p.board.width + '" height="' + p.board.height + '"></a>',
    '<p class="meta">Before <code>' + esc(p.before.file) + '</code> → After <code>' + esc(p.after.file) + '</code> · board ' + p.board.width + '×' + p.board.height + '</p>',
    '</section>'
  ].join('\n')).join('\n');
  const extras = AFTER_ONLY.map(([label, file]) => {
    const full = mustExist(AFTER_DIR, file);
    return '<figure><a href="../after-qa/' + esc(file) + '" target="_blank"><img loading="lazy" src="../after-qa/' + esc(file) + '" alt="' + esc(label) + '"></a><figcaption>' + esc(label) + '<br><code>' + esc(file) + '</code></figcaption></figure>';
  }).join('\n');
  return [
    '<!doctype html>',
    '<html lang="zh-CN"><head><meta charset="utf-8">',
    '<meta name="viewport" content="width=device-width,initial-scale=1">',
    '<title>咪璐库 · 改前改后对比板（QA 证据）</title>',
    '<style>',
    ':root{--ink:#0a1f3d;--paper:#f2f1ec;--accent:#002fa7;--line:#c9c4b6}',
    '*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font-family:"Segoe UI","Microsoft YaHei",system-ui,sans-serif;line-height:1.6}',
    'header{background:var(--ink);color:#f2f1ec;padding:28px 24px}header h1{margin:0 0 6px;font:600 28px/1.3 Georgia,"Noto Serif SC",serif}header p{margin:0;max-width:1100px;opacity:.86}main{max-width:1540px;margin:0 auto;padding:24px}',
    'nav{margin:0 0 24px;font-size:14px}nav a{color:var(--accent);margin-right:16px}',
    'h2{font:600 20px/1.4 "Segoe UI","Microsoft YaHei",sans-serif;margin:30px 0 10px}',
    '.pair{margin:0 0 28px;border-top:2px solid var(--ink);padding-top:16px}',
    '.pair img{display:block;max-width:100%;height:auto;border:1px solid var(--line)}',
    '.meta{font-size:13px;color:#3b4c63;margin:8px 0 0}code{font:12px/1.4 Consolas,monospace;overflow-wrap:anywhere}',
    '.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:18px}',
    'figure{margin:0;background:#fbfaf5;border:1px solid var(--line);border-radius:10px;padding:10px}',
    'figure img{display:block;width:100%;height:auto;border:1px solid #ddd8ca}',
    'figcaption{font-size:13px;padding:8px 2px 2px}',
    'footer{margin-top:36px;padding-top:14px;border-top:1px solid var(--line);font-size:13px;color:#3b4c63}',
    '@media(max-width:720px){main{padding:14px}.meta{font-size:12px}}',
    '</style></head><body>',
    '<header><h1>咪璐库 · 手帐精修：改前 / 改后对比板</h1>',
    '<p>全部像素来自真实 Edge headless 截图（baseline-qa 与 after-qa）。对比板由本地 scripts/design_compare_shots.cjs 用 Jimp + 自带 Open Sans 位图字合成，无外网、无产品改动。点击任意图片可看原尺寸 PNG。</p></header>',
    '<main><nav><a href="#pairs">成对对比（' + manifest.pairs.length + ' 组）</a><a href="#gallery">改后扩展矩阵（' + AFTER_ONLY.length + ' 张）</a><a href="../after-qa/design-visual-report.json">新视觉报告 JSON</a><a href="../after-qa/qa-report.json">回归报告 JSON</a></nav>',
    '<h1 id="pairs" style="font-size:22px">成对对比 · 同一状态 / 同一夹具</h1>',
    boards,
    '<h1 id="gallery" style="font-size:22px;margin-top:36px">改后扩展矩阵 · 亮暗 / 平板 / 长文本 / 设置 / reduced-motion</h1>',
    '<div class="gallery">', extras, '</div>',
    '<footer>QA 实测摘要：design_visual_check <strong>130/130</strong> · webui_conversation_check <strong>58/58</strong> · webui_check <strong>21/21</strong>。完整数值、边界与残余观察见 <a href="../QA.md">QA.md</a>。对第 5 张移动账行与「回到最底部」按钮的几何核验见 QA.md「真实观感风险复核」。</footer>',
    '</main></body></html>'
  ].join('\n');
}

(async () => {
  const started = Date.now();
  const titleFont = await loadFont(FONT_TITLE);
  const smallFont = await loadFont(FONT_SMALL);
  const pairs = [];
  for (const pair of PAIRS) pairs.push(await makeBoard(pair, titleFont, smallFont));
  for (const [, file] of AFTER_ONLY) {
    const full = mustExist(AFTER_DIR, file);
    const img = await Jimp.read(full);
    console.log('EXTRA ' + file + ' ' + img.width + 'x' + img.height);
  }
  const manifest = {
    generatedAt: new Date().toISOString(),
    baselineDir: 'reports/redesign-20261229/baseline-qa',
    afterDir: 'reports/redesign-20261229/after-qa',
    outputDir: 'reports/redesign-20261229/qa-parts',
    pairs,
    afterOnly: AFTER_ONLY.map(([label, file]) => ({ label, file: 'after-qa/' + file }))
  };
  fs.writeFileSync(path.join(OUT, 'compare-manifest.json'), JSON.stringify(manifest, null, 2));
  fs.writeFileSync(path.join(OUT, 'compare-index.html'), buildHtml(manifest));
  console.log('RESULT pairs=' + pairs.length + ' afterOnly=' + AFTER_ONLY.length +
    ' index=reports/redesign-20261229/qa-parts/compare-index.html duration=' + ((Date.now() - started) / 1000).toFixed(2) + 's');
})().catch(err => { console.error(err); process.exit(1); });
