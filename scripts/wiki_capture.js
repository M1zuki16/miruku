(() => {
  /* 页面端 Markdown 抓取器（第三方百科快照用；不是 Node 模块）。
   *
   * 用法 A（自动/ego-browser）：把本文件源码作为字符串传给 page.evaluate，返回 {title,url,md}。
   * 用法 B（手工刷新）：打开目标页 → DevTools Console 粘贴全文得到对象 p；再运行
   *   const a=document.createElement('a'); a.href=URL.createObjectURL(new Blob([p.md],{type:'text/markdown'}));
   *   a.download='wiki-'+p.title+'.md'; a.click();
   *   然后把下载的 .md 按 `data/wiki/README.md` 的流程更新 SOURCES.json（sha256/fetched_at）。
   */
  function cleanText(s) {
    return String(s || '')
      .replace(/\u200b/g, '')
      .replace(/\u00a0/g, ' ')
      .replace(/[ \t]+/g, ' ')
      .replace(/ *\n */g, '\n')
      .replace(/\n{3,}/g, '\n\n')
      .trim();
  }

  function renderInline(node) {
    if (node.nodeType === 3) return node.nodeValue.replace(/\s+/g, ' ');
    if (node.nodeType !== 1) return '';
    const tag = node.tagName.toLowerCase();
    if (tag === 'br') return '\n';
    if (tag === 'script' || tag === 'style' || tag === 'noscript') return '';
    if (tag === 'rt' || tag === 'rp') return '';
    if (tag === 'img') {
      const alt = (node.getAttribute('alt') || '').trim();
      return alt && !/^(File:|文件:)/i.test(alt) ? `〔图：${alt}〕` : '';
    }
    const inner = Array.from(node.childNodes).map(renderInline).join('');
    if (tag === 'strong' || tag === 'b') {
      const t = inner.trim();
      return t ? `**${t}**` : '';
    }
    if (tag === 'em' || tag === 'i') {
      const t = inner.trim();
      return t ? `*${t}*` : '';
    }
    if (tag === 'code') {
      const t = inner.trim();
      return t ? '`' + t + '`' : '';
    }
    if (tag === 'a') {
      const href = node.getAttribute('href') || '';
      const text = inner.trim();
      if (!text) return '';
      if (/^https?:\/\//i.test(href) && !/action=edit/i.test(href)) return `[${text}](${href})`;
      return text;
    }
    return inner;
  }

  const BLOCK = new Set([
    'p', 'div', 'section', 'ul', 'ol', 'dl', 'table', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
    'blockquote', 'pre', 'hr', 'details', 'center', 'figure', 'figcaption',
  ]);

  function hasBlockChild(node) {
    for (const c of node.children || []) if (BLOCK.has(c.tagName.toLowerCase())) return true;
    return false;
  }

  function renderList(list, depth) {
    const out = [];
    const ordered = list.tagName.toLowerCase() === 'ol';
    let n = 0;
    for (const li of list.children) {
      if (li.tagName.toLowerCase() !== 'li') continue;
      n += 1;
      const inlineParts = [];
      const subs = [];
      for (const c of li.childNodes) {
        const t = c.nodeType === 1 ? c.tagName.toLowerCase() : '';
        if (c.nodeType === 1 && (t === 'ul' || t === 'ol')) subs.push(renderList(c, depth + 1));
        else inlineParts.push(renderInline(c));
      }
      const text = cleanText(inlineParts.join('')).replace(/\n+/g, ' ');
      out.push('  '.repeat(depth) + (ordered ? `${n}.` : '-') + ' ' + text);
      subs.forEach(s => out.push(s));
    }
    return out.join('\n');
  }

  function renderDl(dl) {
    const out = [];
    for (const c of dl.children) {
      const tag = c.tagName.toLowerCase();
      const t = cleanText(renderInline(c)).replace(/\n+/g, ' ');
      if (!t) continue;
      out.push(tag === 'dt' ? '**' + t + '**' : ': ' + t);
    }
    return out.join('\n');
  }

  function tableCellText(cell) {
    const clone = cell.cloneNode(true);
    clone.querySelectorAll('br').forEach(br => br.replaceWith('\n'));
    const t = (clone.innerText || clone.textContent || '').replace(/\|/g, '\\|');
    return cleanText(t).replace(/\n+/g, ' ');
  }

  function renderTable(tbl) {
    const rows = Array.from(tbl.querySelectorAll('tr'));
    const grid = [];
    const carry = {};
    for (const tr of rows) {
      const cells = Array.from(tr.children).filter(c => ['td', 'th'].includes(c.tagName.toLowerCase()));
      if (!cells.length) continue;
      const row = [];
      let col = 0;
      const placeCarry = () => {
        while (carry[col] && carry[col].remaining > 0) {
          row[col] = carry[col].text;
          carry[col].remaining -= 1;
          col += 1;
        }
      };
      placeCarry();
      for (const cell of cells) {
        placeCarry();
        const colspan = Math.max(1, parseInt(cell.getAttribute('colspan') || '1', 10) || 1);
        const rowspan = Math.max(1, parseInt(cell.getAttribute('rowspan') || '1', 10) || 1);
        const text = tableCellText(cell);
        for (let k = 0; k < colspan; k += 1) {
          row[col] = text;
          if (rowspan > 1) carry[col] = { text, remaining: rowspan - 1 };
          col += 1;
        }
        placeCarry();
      }
      placeCarry();
      grid.push(row);
    }
    if (!grid.length) return '';
    while (grid.length && grid[0].every(c => !c)) grid.shift();
    if (!grid.length) return '';
    const width = Math.max(...grid.map(r => r.length));
    const pad = r => {
      const x = r.slice();
      while (x.length < width) x.push('');
      return x;
    };
    if (width === 1) return grid.map(r => r[0]).filter(Boolean).join('\n\n');
    const head = pad(grid[0]);
    const lines = ['| ' + head.join(' | ') + ' |', '|' + Array(width).fill('---').join('|') + '|'];
    grid.slice(1).forEach(r => lines.push('| ' + pad(r).join(' | ') + ' |'));
    return lines.join('\n');
  }

  function renderBlocks(container) {
    const out = [];
    let para = [];
    const flush = () => {
      const t = cleanText(para.join(''));
      if (t) out.push(t);
      para = [];
    };
    for (const child of container.childNodes) {
      if (child.nodeType === 3) {
        const raw = child.nodeValue;
        if (raw.trim()) para.push(raw.replace(/\s+/g, ' '));
        continue;
      }
      if (child.nodeType !== 1) continue;
      const tag = child.tagName.toLowerCase();
      if (/^h[1-6]$/.test(tag)) {
        flush();
        const level = Number(tag[1]);
        const t = cleanText(renderInline(child)).replace(/\n+/g, ' ');
        if (t) out.push('#'.repeat(level) + ' ' + t);
        continue;
      }
      if (tag === 'p') {
        flush();
        const t = cleanText(renderInline(child));
        if (t) out.push(t);
        continue;
      }
      if (tag === 'ul' || tag === 'ol') {
        flush();
        const t = renderList(child, 0);
        if (t) out.push(t);
        continue;
      }
      if (tag === 'dl') {
        flush();
        const t = renderDl(child);
        if (t) out.push(t);
        continue;
      }
      if (tag === 'table') {
        flush();
        const t = renderTable(child);
        if (t) out.push(t);
        continue;
      }
      if (tag === 'blockquote') {
        flush();
        const t = cleanText(renderBlocks(child));
        if (t) out.push(t.split('\n').map(x => '> ' + x).join('\n'));
        continue;
      }
      if (tag === 'pre') {
        flush();
        const t = (child.innerText || child.textContent || '').replace(/```/g, "'''");
        if (t.trim()) out.push('```\n' + t.trim() + '\n```');
        continue;
      }
      if (tag === 'hr') {
        flush();
        out.push('---');
        continue;
      }
      if (tag === 'details') {
        flush();
        const sum = child.querySelector('summary');
        const st = sum ? cleanText(renderInline(sum)) : '';
        const body = cleanText(renderBlocks(child));
        if (st) out.push('**' + st + '**');
        if (body) out.push(body);
        continue;
      }
      if (['div', 'section', 'center', 'figure', 'figcaption', 'span'].includes(tag)) {
        if (hasBlockChild(child) || tag === 'center' || tag === 'figure') {
          flush();
          const t = cleanText(renderBlocks(child));
          if (t) out.push(t);
        } else {
          para.push(renderInline(child));
        }
        continue;
      }
      para.push(renderInline(child));
    }
    flush();
    return out.join('\n\n');
  }

  const content =
    document.querySelector('#mw-content-text .mw-parser-output') ||
    document.querySelector('#mw-content-text') ||
    document.body;
  const clone = content.cloneNode(true);
  const kill = [
    '.mw-editsection', '.navbox', '.noprint', '.reference', '.mw-references-wrap',
    '.printfooter', '.catlinks', '#toc', '.toc', 'style', 'script', 'noscript',
    '.mw-collapsible-toggle', '.mw-empty-elt', '.mw-indicators', '.sistersitebox',
    '.ambox', '.metadata', '.mw-cite-backlink', '.infoBox', '.infobox-incompleted',
    '.moe-card', 'figure', '.ad', '.adsbygoogle', '.mw-kartographer-container',
  ];
  kill.forEach(sel => clone.querySelectorAll(sel).forEach(n => n.remove()));
  clone.querySelectorAll('*').forEach(n => {
    const s = n.getAttribute && n.getAttribute('style');
    if (s && /display\s*:\s*none/i.test(s)) n.remove();
  });
  const body = cleanText(renderBlocks(clone));
  const title = (document.querySelector('#firstHeading') || {}).innerText || document.title;
  const head =
    '<!-- source: ' + location.href + ' | fetched: 2026-12-07 | third-party wiki snapshot; ' +
    'numbers must come from tools -->\n# ' + cleanText(title) + '\n\n';
  return { title, url: location.href, md: head + body + '\n' };
})()
