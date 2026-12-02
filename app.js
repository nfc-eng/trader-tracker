(() => {
const T = window.Teeter;
const $ = s => document.querySelector(s);
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const ARROW = {
  up: '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M7 1.5 12 8H2Z" fill="currentColor"/></svg>',
  down: '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M7 12.5 2 6h10Z" fill="currentColor"/></svg>'
};

let EQ, PACK, filter = 'recent', range = 'all', chartOpen = false, booted = false, packSig = '';
let noteItems = [], notesShown = 3;

function piece(h, m) {
  const h12 = (h % 12) || 12;
  const mm = m === 0 ? '' : ':' + String(m).padStart(2, '0');
  return { text: h12 + mm, ap: h < 12 ? 'am' : 'pm' };
}
function clock(raw) {
  const s = String(raw || '').trim();
  if (!s || s === '\u2014' || s === '-' || s === 'None') return '';
  const range = s.match(/^(\d{1,2}):(\d{2})\s*(?:[-–]|to)\s*(\d{1,2}):(\d{2})/i);
  if (range) {
    const a = piece(+range[1], +range[2]);
    const b = piece(+range[3], +range[4]);
    if (a.ap === b.ap) return a.text + ' to ' + b.text + ' ' + b.ap;
    return a.text + ' ' + a.ap + ' to ' + b.text + ' ' + b.ap;
  }
  const one = s.match(/^(\d{1,2}):(\d{2})/);
  if (one) {
    const a = piece(+one[1], +one[2]);
    const rest = s.slice(one[0].length).replace(/^[\s,]+/, '').trim();
    if (/^ET\b/i.test(rest)) return a.text + ' ' + a.ap;
    return a.text + ' ' + a.ap + (rest ? ' ' + rest : '');
  }
  return s;
}
function cleanNote(text) {
  return String(text || '').replace(/(?:\s+https?:\/{0,2})+\s*$/gi, '').trim();
}
function dayLabel(iso) {
  const p = T.partsOf(iso);
  return p.dowName + ' ' + p.mon + ' ' + p.d;
}
function sym(s) {
  return '<span class="sym ' + (s === 'TQQQ' ? 'tq' : 'sq') + '">' + esc(s) + '</span>';
}
function impactWord(imp) {
  if (imp === 'good') return 'Good for the Nasdaq.';
  if (imp === 'bad') return 'Bad for the Nasdaq.';
  if (imp === 'neutral') return 'Neutral for the Nasdaq.';
  return '';
}
function noteBlock(details) {
  if (!details) return '';
  const html = esc(details).replace(/\n\n/g, '</p><p>').replace(/\n/g, '<br>');
  return '<details class="raw"><summary><span class="open">Show original note</span><span class="shut">Hide original note</span></summary><p>' + html + '</p></details>';
}

function deltaHTML(line) {
  if (line.dir === 'flat') return '<p class="delta flat">' + esc(line.text) + '</p>';
  const parts = line.text.match(/^(.*?) ([+\u2212]\$[\d,]+\.\d{2} \([+\u2212][\d.]+%\))$/);
  if (!parts) return '<p class="delta ' + line.dir + '">' + ARROW[line.dir] + esc(line.text) + '</p>';
  return '<p class="delta ' + line.dir + '"><span>' + esc(parts[1]) + '</span>' + ARROW[line.dir] + '<span>' + esc(parts[2]) + '</span></p>';
}

function geometry(points, baseline, w, h) {
  const padT = 10, padB = 10;
  if (!points.length) {
    return { dot: { x: w / 2, y: h / 2 }, y0: h / 2, x: () => w / 2, y: () => h / 2 };
  }
  const vals = points.map(p => Number(p.v));
  let lo = Math.min(baseline, ...vals);
  let hi = Math.max(baseline, ...vals);
  if (hi - lo < 0.4) {
    const mid = (hi + lo) / 2;
    lo = mid - 0.2;
    hi = mid + 0.2;
  } else {
    const pad = (hi - lo) * 0.12;
    lo -= pad;
    hi += pad;
  }
  const y = v => padT + (1 - (v - lo) / (hi - lo)) * (h - padT - padB);
  const x = i => points.length === 1 ? w / 2 : (i / (points.length - 1)) * (w - 2) + 1;
  return { y0: y(baseline), x, y, lo, hi };
}

function pathD(points, g) {
  return points.map((p, i) => (i ? 'L' : 'M') + g.x(i).toFixed(1) + ',' + g.y(Number(p.v)).toFixed(1)).join('');
}

function drawSpark(rep) {
  const svg = $('#spark');
  const btn = $('#sparkBtn');
  const life = T.lifeLine(rep);
  btn.classList.toggle('up', life.dir === 'up');
  btn.classList.toggle('down', life.dir === 'down');
  const w = 640, h = 76;
  const pts = rep.points;
  const base = rep.life.start;
  if (life.dot || pts.length < 2) {
    svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
    svg.innerHTML = '<circle cx="320" cy="38" r="4.5" fill="currentColor"/>';
    $('#caption').hidden = false;
    $('#caption').textContent = life.caption || life.text;
  } else {
    svg.setAttribute('preserveAspectRatio', 'none');
    const g = geometry(pts, base, w, h);
    svg.innerHTML = '<line class="base" x1="0" x2="640" y1="' + g.y0.toFixed(1) + '" y2="' + g.y0.toFixed(1) + '" stroke-dasharray="2 4" stroke-width="1" vector-effect="non-scaling-stroke"/>' +
      '<path d="' + pathD(pts, g) + '" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>';
    $('#caption').hidden = true;
  }
  const end = rep.last ? dayLabel(rep.last.date) : 'the latest price';
  const start = rep.first ? dayLabel(rep.first.date) : 'the start';
  const verb = chartOpen ? 'Close the chart.' : 'Open the chart.';
  btn.setAttribute('aria-label', 'Equity from ' + start + ' to ' + end + ', ' + T.fmtDol(rep.life.start) + ' to ' + T.fmtDol(rep.life.current) + '. Dotted line is the $100 start. ' + verb);
}

function tradesIn(pack, dates) {
  const set = {};
  dates.forEach(d => { set[d] = true; });
  return (pack.trades || []).filter(t => set[t.date]);
}

function drawChart() {
  if (!chartOpen || !EQ) return;
  const spec = T.rangePoints(EQ, range);
  const svg = $('#chart');
  const w = 640, h = 260;
  const pts = spec.points;
  const g = geometry(pts, spec.baseline, w, h);
  let marks = '';
  const dates = range === '1d' && spec.day ? [spec.day.date] : (spec.days ? spec.days.map(d => d.date) : []);
  if (range !== 'all' && pts.length > 1) {
    tradesIn(PACK, dates).forEach(t => {
      let best = 0, bd = Infinity;
      const target = new Date(t.time).getTime();
      pts.forEach((p, i) => {
        const d = Math.abs(new Date(p.t).getTime() - target);
        if (d < bd) { bd = d; best = i; }
      });
      const x = g.x(best), y = g.y(Number(pts[best].v));
      const up = t.side === 'buy';
      const col = t.symbol === 'TQQQ' ? 'var(--tq)' : 'var(--sq)';
      const dAttr = up
        ? 'M' + x.toFixed(1) + ',' + (y - 8).toFixed(1) + ' l4.5,7 h-9 z'
        : 'M' + x.toFixed(1) + ',' + (y + 8).toFixed(1) + ' l4.5,-7 h-9 z';
      marks += '<path data-n="' + t.n + '" d="' + dAttr + '" fill="' + col + '"/>';
    });
  }
  if (pts.length < 2) {
    svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
    svg.innerHTML = '<circle cx="320" cy="130" r="5" fill="currentColor"/>';
    svg.setAttribute('aria-label', 'One price so far, ' + T.fmtDol(pts.length ? pts[0].v : spec.baseline) + '.');
  } else {
    svg.setAttribute('preserveAspectRatio', 'none');
    svg.innerHTML = '<line class="base" x1="0" x2="640" y1="' + g.y0.toFixed(1) + '" y2="' + g.y0.toFixed(1) + '" stroke-dasharray="3 5" stroke-width="1" vector-effect="non-scaling-stroke"/>' +
      '<path d="' + pathD(pts, g) + '" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>' + marks;
    const baseWord = spec.kind === 'all' ? 'Dotted line is the $100 start.' : 'Dotted line is the open of this view, ' + T.fmtDol(spec.baseline) + '.';
    svg.setAttribute('aria-label', 'Account value, ' + pts.length + ' prices, from ' + T.fmtDol(pts[0].v) + ' to ' + T.fmtDol(pts[pts.length - 1].v) + '. ' + baseWord);
  }
  const last = pts[pts.length - 1];
  const first = pts[0];
  if (last && first) {
    const move = T.round2(Number(last.v) - Number(spec.baseline));
    const dir = Math.abs(move) < 0.005 ? 'flat' : (move > 0 ? 'up' : 'down');
    svg.style.color = dir === 'flat' ? 'var(--ink)' : dir === 'up' ? 'var(--up)' : 'var(--down)';
    const from = spec.kind === 'all' ? 'the $100 start' : 'the open';
    const bit = dir === 'flat' ? '$0.00 flat from ' + from : T.fmtDol(move, true) + ' from ' + from;
    $('#readout').textContent = dayLabel(last.t.slice(0, 10)) + ', ' + (T.fmtTime(last.t) || '') + ' ET. ' + T.fmtDol(last.v) + ', ' + bit + '.';
  } else {
    $('#readout').textContent = 'No prices in this range.';
  }
  const table = $('#seriesTable');
  if (spec.kind === '1d' && spec.day) {
    const d = spec.day;
    const vals = pts.map(p => Number(p.v));
    const hi = vals.length ? Math.max(...vals) : d.high;
    const lo = vals.length ? Math.min(...vals) : d.low;
    table.innerHTML = '<caption class="sr">Dec 1 session prices</caption><tbody>' +
      rowPair('Open', T.fmtDol(d.open)) + rowPair('High', T.fmtDol(hi)) + rowPair('Low', T.fmtDol(lo)) + rowPair('Last', T.fmtDol(d.close)) + '</tbody>';
    table.querySelector('caption').textContent = dayLabel(d.date) + ' prices';
  } else {
    const days = spec.kind === '1w' ? spec.days : EQ.daily;
    table.innerHTML = '<caption class="sr">Daily closes</caption><thead><tr><th>Session</th><th class="num">Close</th><th class="num">Change</th></tr></thead><tbody>' +
      days.map(d => {
        const ch = T.round2(Number(d.close) - Number(d.open));
        const cls = Math.abs(ch) < 0.005 ? '' : (ch > 0 ? 'up' : 'down');
        const txt = Math.abs(ch) < 0.005 ? '$0.00 flat' : T.fmtDol(ch, true);
        return '<tr><td>' + esc(dayLabel(d.date)) + '</td><td class="num">' + T.fmtDol(d.close) + '</td><td class="num ' + cls + '">' + txt + '</td></tr>';
      }).join('') + '</tbody>';
  }
}

function rowPair(k, v) {
  return '<tr><th>' + k + '</th><td class="num">' + v + '</td></tr>';
}

function renderHero(animate) {
  const rep = T.report(EQ);
  const life = T.lifeLine(rep);
  const session = T.sessionLine(rep);
  const status = T.statusLine(rep, PACK.open_positions || [], PACK.trades || []);
  const value = $('#value');
  value.setAttribute('aria-label', 'Account value ' + T.fmtDol(rep.life.current));
  if (animate && !matchMedia('(prefers-reduced-motion: reduce)').matches) countUp(value, rep.life.start, rep.life.current);
  else value.textContent = T.fmtDol(rep.life.current);
  $('#sessionLine').outerHTML = deltaHTML(session).replace('<p ', '<p id="sessionLine" ');
  $('#lifeLine').outerHTML = deltaHTML(life).replace('<p ', '<p id="lifeLine" ');
  $('#sentence').textContent = status.sentence;
  $('#dot').className = 'dot ' + status.dot;
  $('#updated').textContent = status.updated;
  $('#updated').classList.toggle('behind', status.dot === 'stale');
  document.title = T.pageTitle(rep);
  const desc = T.metaDescription(rep);
  const md = document.querySelector('meta[name="description"]');
  if (md) md.setAttribute('content', desc);
  drawSpark(rep);
  if (chartOpen) drawChart();
  const n = (PACK.trades || []).length;
  const sessions = (EQ.daily || []).length;
  const through = rep.asOf ? (dayLabel(rep.asOf.slice(0, 10)) + ' at ' + T.fmtTime(rep.asOf) + ' ET') : 'the latest file';
  $('#footstat').textContent = n + ' orders across ' + sessions + ' sessions, through ' + through + '.';
  $('#live').textContent = T.pageTitle(rep) + '. ' + session.text + '. ' + life.text + '. ' + status.sentence + ' ' + status.updated + '.';
}

function countUp(el, from, to) {
  const dur = 520;
  const t0 = performance.now();
  const set = v => { el.textContent = T.fmtDol(v); };
  set(from);
  function frame(now) {
    const t = Math.min(1, (now - t0) / dur);
    const e = 1 - Math.pow(1 - t, 3);
    if (t < 1) { set(from + (to - from) * e); requestAnimationFrame(frame); }
    else set(to);
  }
  requestAnimationFrame(frame);
}

function tradeByN(n) {
  return (PACK.trades || []).find(t => t.n === n);
}

function pnlOwner() {
  const owner = {};
  (PACK.trades || []).forEach(t => {
    if (!t.result) return;
    const id = t.result.rt;
    if (owner[id] == null || t.n > owner[id]) owner[id] = t.n;
  });
  return owner;
}
function renderRows() {
  const box = $('#tradeRows');
  const trades = PACK.trades || [];
  const rts = PACK.round_trips || [];
  const owner = pnlOwner();
  let html = '';
  if (filter === 'recent') {
    const rows = trades.slice(-5).reverse();
    html = rows.map(t => {
      const showPnl = t.result && owner[t.result.rt] === t.n;
      const pnl = showPnl
        ? '<span class="money ' + (t.result.pnl > 0 ? 'up' : t.result.pnl < 0 ? 'down' : '') + '">' + T.fmtDol(t.result.pnl, true) + '</span>'
        : '<span class="money">' + T.fmtDol(t.notional) + '</span>';
      const pre = t.session === 'pre-market' ? ', pre-market' : '';
      const sleeve = t.sleeve ? esc(t.sleeve.charAt(0).toUpperCase() + t.sleeve.slice(1)) + ' sleeve.' : '';
      return '<details class="trade"><summary><span>' + esc(T.fmtTime(t.time)) + ' <span class="when">' + (t.side === 'buy' ? 'Bought' : 'Sold') + '</span> ' + sym(t.symbol) + esc(pre) + '</span>' + pnl + '</summary><div class="trade-body"><p>' + esc(t.why || 'No plain-English note on this order.') + '</p><p class="meta">' + esc(T.trimShares(t.shares)) + ' shares at ' + T.fmtDol(t.price) + '. ' + sleeve + '</p>' + noteBlock(t.details) + '</div></details>';
    }).join('') || '<p class="meta">No trades recorded yet.</p>';
  } else {
    const rows = rts.slice().sort((a, b) => filter === 'best' ? b.pnl - a.pnl : a.pnl - b.pnl).slice(0, 5);
    html = rows.map(r => {
      const ent = tradeByN(r.entry_n[0]) || {};
      const ex = tradeByN(r.exit_n[0]) || {};
      const cls = r.pnl > 0 ? 'up' : r.pnl < 0 ? 'down' : '';
      const notes = [ent.details, ex.details].filter(Boolean).join('\n\n');
      return '<details class="trade"><summary><span>' + esc(dayLabel(r.date)) + ' ' + sym(r.symbol) + ' <span class="when">' + esc(T.holdWords(r.hold_min)) + '</span></span><span class="money ' + cls + '">' + T.fmtDol(r.pnl, true) + '</span></summary><div class="trade-body"><p class="meta">Put in ' + T.fmtDol(r.cost) + ', got back ' + T.fmtDol(r.proceeds) + '. Held ' + esc(T.holdWords(r.hold_min)) + '.</p><p><strong>Why it bought.</strong> ' + esc(r.entry_why || ent.why || 'No note on the buy.') + '</p><p><strong>Why it sold.</strong> ' + esc(r.exit_why || ex.why || 'No note on the sell.') + '</p>' + noteBlock(notes) + '</div></details>';
    }).join('') || '<p class="meta">No finished trades yet.</p>';
  }
  box.innerHTML = html;
  document.querySelectorAll('#tradeFilter button').forEach(b => {
    const on = b.dataset.f === filter;
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
}

function renderDays() {
  const days = (EQ.daily || []).slice().reverse();
  $('#days').innerHTML = days.map(d => {
    const ts = (PACK.trades || []).filter(t => t.date === d.date).slice().reverse();
    const cls = d.pnl > 0 ? 'up' : d.pnl < 0 ? 'down' : '';
    const pnl = Math.abs(d.pnl) < 0.005 ? '$0.00 flat' : T.fmtDol(d.pnl, true);
    const owner = pnlOwner();
    const inner = ts.map(t => {
      const showPnl = t.result && owner[t.result.rt] === t.n;
      const pnl = showPnl ? ' <span class="' + (t.result.pnl >= 0 ? 'up' : 'down') + '">' + T.fmtDol(t.result.pnl, true) + '</span>' : '';
      return '<div class="tr"><strong>' + esc(T.fmtTime(t.time)) + ' ' + (t.side === 'buy' ? 'Bought' : 'Sold') + ' ' + sym(t.symbol) + '</strong> <span class="money">' + T.fmtDol(t.notional) + pnl + '</span><p>' + esc(t.why || '') + '</p></div>';
    }).join('') || '<p class="meta">No orders this session.</p>';
    return '<details class="fold day"><summary>' + esc(dayLabel(d.date)) + ', ' + ts.length + ' order' + (ts.length === 1 ? '' : 's') + ', <span class="' + cls + '">' + pnl + '</span></summary><div class="body">' + inner + '</div></details>';
  }).join('');
}

function renderNotes() {
  const slice = noteItems.slice(0, notesShown);
  $('#notes').innerHTML = slice.map(n => {
    const when = dayLabel(n.date) + (clock(n.time) ? ', ' + clock(n.time) : '');
    const imp = impactWord(n.impact);
    const src = n.source && n.text.indexOf(n.source) === -1 ? ' ' + n.source + '.' : '';
    return '<li><time>' + esc(when) + '</time>' + esc(cleanNote(n.text)) + esc(src) + (imp ? ' <span class="impact ' + esc(n.impact) + '">' + esc(imp) + '</span>' : '') + '</li>';
  }).join('') || '<li>MCP has not logged a research note yet.</li>';
  const more = $('#moreNotes');
  const rest = noteItems.length - notesShown;
  if (noteItems.length > 3 && notesShown <= 3) {
    more.hidden = false;
    more.textContent = 'Show the other ' + rest + ' notes';
  } else if (notesShown > 3) {
    more.hidden = false;
    more.textContent = 'Show only the latest 3';
  } else more.hidden = true;
}

function renderDoing() {
  const copy = T.doingCopy(PACK.open_positions || [], PACK.trades || [], PACK.round_trips || []);
  let html = copy.sentences.map(s => '<p>' + esc(s) + '</p>').join('');
  if (copy.quote) {
    html += '<p class="q-label">MCP\'s note on the last order</p><blockquote class="quote"><p>"' + esc(copy.quote) + '"</p></blockquote>';
  }
  $('#doing').innerHTML = html;
}

function apply(eq, pack, opts) {
  EQ = eq;
  PACK = pack;
  const sig = [eq.generated_at, eq.as_of, eq.current_value, (pack.trades || []).length].join('|');
  renderHero(opts.animate && !booted);
  if (sig !== packSig) {
    packSig = sig;
    noteItems = T.noteList(pack.news || {});
    notesShown = 3;
    renderRows();
    renderDays();
    renderNotes();
    renderDoing();
  }
  booted = true;
}

async function refresh(animate) {
  try {
    const [er, tr] = await Promise.all([
      fetch('/data/equity.json', { cache: 'no-store' }),
      fetch('/data/trades.json', { cache: 'no-store' })
    ]);
    if (!er.ok || !tr.ok) throw new Error('status');
    apply(await er.json(), await tr.json(), { animate: !!animate });
  } catch (err) {
    $('#sentence').textContent = "Couldn't load a newer copy. Showing the last numbers shipped with this page.";
    $('#dot').className = 'dot stale';
  }
}

$('#sparkBtn').addEventListener('click', () => {
  chartOpen = !chartOpen;
  $('#chartPanel').hidden = !chartOpen;
  $('#sparkBtn').setAttribute('aria-expanded', chartOpen ? 'true' : 'false');
  if (EQ) drawSpark(T.report(EQ));
  if (chartOpen) drawChart();
});
document.querySelectorAll('#chartPanel .seg button').forEach(b => b.addEventListener('click', () => {
  range = b.dataset.range;
  document.querySelectorAll('#chartPanel .seg button').forEach(x => x.setAttribute('aria-pressed', x === b ? 'true' : 'false'));
  drawChart();
}));
$('#chart').addEventListener('click', e => {
  const mark = e.target.closest('[data-n]');
  if (!mark || !PACK) return;
  const t = tradeByN(Number(mark.getAttribute('data-n')));
  if (!t) return;
  $('#readout').textContent = (t.side === 'buy' ? 'Bought ' : 'Sold ') + t.symbol + ' at ' + T.fmtTime(t.time) + ' ET. ' + (t.why || '');
});
$('#tradeFilter').addEventListener('click', e => {
  const b = e.target.closest('button');
  if (!b) return;
  filter = b.dataset.f;
  renderRows();
});
$('#moreNotes').addEventListener('click', () => {
  notesShown = notesShown > 3 ? 3 : noteItems.length;
  renderNotes();
});

let focusTimer = 0;
function onFocus() {
  if (document.visibilityState === 'hidden') return;
  clearTimeout(focusTimer);
  focusTimer = setTimeout(() => refresh(false), 80);
}
addEventListener('focus', onFocus);
document.addEventListener('visibilitychange', onFocus);

refresh(true);
})();
