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
const NOTE_STEP = 10;
const NOTE_CAP = 33;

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

const motionOff = matchMedia('(prefers-reduced-motion: reduce)').matches;
let sparkDrawn = '', chartDrawn = '';

function revealLine(svg, tokenRef) {
  const token = ++tokenRef.n;
  const path = svg.querySelector('path.line');
  const marks = [...svg.querySelectorAll('g.mk')];
  if (!path || typeof path.getTotalLength !== 'function') return tokenRef;
  let len = 0;
  try { len = path.getTotalLength(); } catch (e) { len = 0; }
  if (!len) return tokenRef;
  path.style.strokeDasharray = String(len);
  if (motionOff) {
    path.style.strokeDashoffset = '0';
    return tokenRef;
  }
  path.style.strokeDashoffset = String(len);
  marks.forEach(m => { m.style.opacity = '0'; });
  const t0 = performance.now();
  const dur = 1600;
  function frame(now) {
    if (tokenRef.n !== token) return;
    const t = Math.min(1, (now - t0) / dur);
    const e = 1 - Math.pow(1 - t, 3);
    path.style.strokeDashoffset = String(len * (1 - e));
    marks.forEach(m => {
      const at = Number(m.getAttribute('data-x')) / 640;
      if (e < at) { m.style.opacity = '0'; return; }
      const age = Math.min(1, ((e - at) * dur) / 220);
      const s = 0.4 + 0.6 * age;
      m.style.opacity = '1';
      m.style.transform = 'scale(' + s.toFixed(3) + ')';
    });
    if (t < 1) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
  return tokenRef;
}
const sparkTok = { n: 0 }, chartTok = { n: 0 };

function drawSpark(rep) {
  const svg = $('#spark');
  const btn = $('#sparkBtn');
  const life = T.lifeLine(rep);
  btn.classList.toggle('up', life.dir === 'up');
  btn.classList.toggle('down', life.dir === 'down');
  const w = 640, h = 76;
  const pts = rep.points || [];
  const base = Number.isFinite(rep.life.start) ? rep.life.start : 100;
  if (!rep.life.ok || life.dot || pts.length < 2) {
    svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
    svg.innerHTML = '<circle cx="320" cy="38" r="4.5" fill="currentColor"/>';
    if (life.caption) {
      $('#caption').hidden = false;
      $('#caption').textContent = life.caption;
    } else $('#caption').hidden = true;
  } else {
    svg.setAttribute('preserveAspectRatio', 'none');
    const g = geometry(pts, base, w, h);
    const d = pathD(pts, g);
    svg.innerHTML = '<line class="base" x1="0" x2="640" y1="' + g.y0.toFixed(1) + '" y2="' + g.y0.toFixed(1) + '" stroke-dasharray="2 4" stroke-width="1" vector-effect="non-scaling-stroke"/>' +
      '<path class="line" d="' + d + '" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>';
    $('#caption').hidden = true;
    if (d !== sparkDrawn) { sparkDrawn = d; revealLine(svg, sparkTok); }
  }
  const end = rep.last ? dayLabel(rep.last.date) : 'the latest price';
  const start = rep.first ? dayLabel(rep.first.date) : 'the start';
  const verb = chartOpen ? 'Close the chart.' : 'Open the chart.';
  const from = Number.isFinite(rep.life.start) ? T.fmtDol(rep.life.start) : 'the start';
  const to = Number.isFinite(rep.life.current) ? T.fmtDol(rep.life.current) : 'the latest price';
  btn.setAttribute('aria-label', 'Equity from ' + start + ' to ' + end + ', ' + from + ' to ' + to + '. Dotted line is the $100 start. ' + verb);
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
      marks += '<g class="mk" data-x="' + x.toFixed(1) + '" data-n="' + t.n + '"><circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="22" fill="transparent"/>' +
        '<path d="' + dAttr + '" fill="' + col + '"/></g>';
    });
  }
  if (pts.length < 2) {
    svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
    svg.innerHTML = '<circle cx="320" cy="130" r="5" fill="currentColor"/>';
    svg.setAttribute('aria-label', 'One price so far, ' + T.fmtDol(pts.length ? pts[0].v : spec.baseline) + '.');
  } else {
    svg.setAttribute('preserveAspectRatio', 'none');
    const line = pathD(pts, g);
    svg.innerHTML = '<line class="base" x1="0" x2="640" y1="' + g.y0.toFixed(1) + '" y2="' + g.y0.toFixed(1) + '" stroke-dasharray="3 5" stroke-width="1" vector-effect="non-scaling-stroke"/>' +
      '<path class="line" d="' + line + '" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>' + marks;
    if (line !== chartDrawn) { chartDrawn = line; revealLine(svg, chartTok); }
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
  const tradeList = $('#chartTrades');
  if (tradeList) {
    if (range === 'all') tradeList.innerHTML = '';
    else {
      const dayKey = dates.length === 1 ? dates[0] : '';
      const shown = T.tradeEvents(PACK.trades || [], dayKey).filter(e => dates.indexOf(e.date) !== -1);
      tradeList.innerHTML = shown.length
        ? shown.map(e => '<li><button type="button" data-n="' + e.n + '">' + esc(T.fmtTime(e.time)) + ' ' + (e.side === 'buy' ? 'Bought' : 'Sold') + ' ' + esc(e.symbol) + (e.money ? ' ' + esc(e.money) : '') + '</button></li>').join('')
        : '<li>No trades in this view.</li>';
    }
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
  const status = T.statusLine(rep, PACK.open_positions || []);
  const value = $('#value');
  const shown = rep.life.ok ? T.fmtDol(rep.life.current) : 'No prices yet';
  value.setAttribute('aria-label', rep.life.ok ? ('Account value ' + shown) : 'No prices yet');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (animate && rep.life.ok && !reduced && value.textContent !== shown) countUp(value, rep.life.start, rep.life.current);
  else value.textContent = shown;
  const since = rep.first ? (T.partsOf(rep.first.date).mon + ' ' + T.partsOf(rep.first.date).d) : 'the start';
  const rangeGroup = document.querySelector('#chartPanel .seg');
  if (rangeGroup) rangeGroup.setAttribute('aria-label', 'Account value: one day, one week, or since ' + since);
  $('#sparkBtn').disabled = !rep.life.ok;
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
  const today = EQ ? T.report(EQ).et.iso : '';
  let html = '';
  if (filter === 'recent') {
    const rows = T.recentEvents(trades, today);
    html = rows.map(ev => {
      const money = ev.money ? '<span class="money ' + esc(ev.dir) + '">' + esc(ev.money) + '</span>' : '<span class="money"></span>';
      const pre = ev.pre ? ', before the open' : '';
      return '<details class="trade"><summary><span>' + esc(ev.when) + ' <span class="when">' + (ev.side === 'buy' ? 'Bought' : 'Sold') + '</span> ' + sym(ev.symbol) + '</span>' + money + '</summary><div class="trade-body"><p>' + esc(ev.why || 'No plain-English note on this order.') + '</p><p class="meta">' + esc(ev.detail) + esc(pre) + '</p>' + noteBlock(ev.note) + '</div></details>';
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
  const fewer = $('#fewerNotes');
  const capped = notesShown >= NOTE_CAP;
  const moreLeft = noteItems.length > notesShown;
  if (moreLeft && !capped) {
    more.hidden = false;
    more.disabled = false;
    more.textContent = "Show MCP's earlier notes";
  } else if (moreLeft && capped) {
    more.hidden = false;
    more.disabled = true;
    more.textContent = 'Showing ' + notesShown + ' of ' + noteItems.length + ' notes. Older notes stay in the data file.';
  } else more.hidden = true;
  if (fewer) fewer.hidden = notesShown <= 3;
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
  const note = $('#loadNote');
  if (note) note.hidden = true;
  const retry = $('#retry');
  if (retry) retry.hidden = true;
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
    const day = ($('#updated').getAttribute('data-dow') || 'the last session');
    const msg = day === 'the last session'
      ? "Couldn't load the latest data."
      : "Couldn't load the latest data. Showing " + day + "'s close.";
    $('#sentence').textContent = msg;
    $('#dot').className = 'dot stale';
    const note = $('#loadNote');
    if (note) note.hidden = true;
    $('#retry').hidden = false;
    $('#sparkBtn').disabled = true;
    if (chartOpen) {
      chartOpen = false;
      $('#chartPanel').hidden = true;
      document.querySelector('.hero-chart').classList.remove('is-open');
    }
  }
}

$('#sparkBtn').addEventListener('click', () => {
  if ($('#sparkBtn').disabled) return;
  chartOpen = !chartOpen;
  $('#chartPanel').hidden = !chartOpen;
  document.querySelector('.hero-chart').classList.toggle('is-open', chartOpen);
  $('#sparkBtn').setAttribute('aria-expanded', chartOpen ? 'true' : 'false');
  const cue = $('#chartCue');
  if (cue) cue.textContent = chartOpen ? 'Close chart' : 'Chart';
  if (EQ) drawSpark(T.report(EQ));
  if (chartOpen) drawChart();
});
document.querySelectorAll('#chartPanel .seg button').forEach(b => b.addEventListener('click', () => {
  range = b.dataset.range;
  document.querySelectorAll('#chartPanel .seg button').forEach(x => x.setAttribute('aria-pressed', x === b ? 'true' : 'false'));
  drawChart();
}));
function showTrade(n) {
  const t = tradeByN(Number(n));
  if (!t) return;
  $('#readout').textContent = (t.side === 'buy' ? 'Bought ' : 'Sold ') + t.symbol + ' at ' + T.fmtTime(t.time) + ' ET. ' + (t.why || '');
}
$('#chart').addEventListener('click', e => {
  const mark = e.target.closest('[data-n]');
  if (!mark || !PACK) return;
  showTrade(mark.getAttribute('data-n'));
});
const chartTrades = $('#chartTrades');
if (chartTrades) chartTrades.addEventListener('click', e => {
  const b = e.target.closest('[data-n]');
  if (b) showTrade(b.getAttribute('data-n'));
});
$('#tradeFilter').addEventListener('click', e => {
  const b = e.target.closest('button');
  if (!b) return;
  filter = b.dataset.f;
  renderRows();
});
$('#moreNotes').addEventListener('click', () => {
  if ($('#moreNotes').disabled) return;
  notesShown = Math.min(NOTE_CAP, noteItems.length, notesShown + NOTE_STEP);
  renderNotes();
});
$('#fewerNotes').addEventListener('click', () => {
  notesShown = 3;
  renderNotes();
  const btn = $('#moreNotes');
  if (btn && !btn.hidden) {
    btn.focus();
    btn.scrollIntoView({ block: 'center' });
  }
});
$('#retry').addEventListener('click', () => refresh(false));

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
