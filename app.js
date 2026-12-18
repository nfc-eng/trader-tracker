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

function geometry(points, baseline, w, h, extra, frame) {
  const plotL = frame ? frame.plotL : 1;
  const plotR = frame ? frame.plotR : w - 1;
  const plotT = frame ? frame.plotT : 10;
  const plotB = frame ? frame.plotB : h - 10;
  const pad = frame && frame.pad != null ? frame.pad : 0.12;
  const box = { plotL, plotR, plotT, plotB };
  if (!points.length) {
    return { dot: { x: w / 2, y: h / 2 }, y0: h / 2, x: () => w / 2, y: () => h / 2, lo: Number(baseline) || 0, hi: Number(baseline) || 0, frame: box };
  }
  const vals = points.map(p => Number(p.v));
  (extra || []).forEach(v => { if (Number.isFinite(v)) vals.push(v); });
  let lo = Math.min(baseline, ...vals);
  let hi = Math.max(baseline, ...vals);
  if (hi - lo < 0.4) {
    const mid = (hi + lo) / 2;
    lo = mid - 0.2;
    hi = mid + 0.2;
  } else {
    const slack = (hi - lo) * pad;
    lo -= slack;
    hi += slack;
  }
  const y = v => plotT + (1 - (v - lo) / (hi - lo)) * (plotB - plotT);
  const times = points.map(p => Date.parse(p.t));
  const t0 = times[0];
  const t1 = times[times.length - 1];
  const spanT = (t1 - t0) || 1;
  const x = frame && frame.time
    ? i => plotL + ((times[i] - t0) / spanT) * (plotR - plotL)
    : i => points.length === 1 ? (plotL + plotR) / 2 : plotL + (i / (points.length - 1)) * (plotR - plotL);
  return { y0: y(baseline), x, y, lo, hi, t0, t1, frame: box };
}

function pathD(points, g) {
  return points.map((p, i) => (i ? 'L' : 'M') + g.x(i).toFixed(1) + ',' + g.y(Number(p.v)).toFixed(1)).join('');
}

const motionOff = matchMedia('(prefers-reduced-motion: reduce)').matches;
let sparkDrawn = '', chartDrawn = '', chartDataKey = '';
const sparkTok = { n: 0 };
const DAY_MS = 22000, WEEK_MS = 34000, ALL_MS = 22000, HOLD_MS = 4200, HOLD_CLOSE_MS = 2600;
const SPEEDS = [1, 2, 4];
const replay = {
  playing: false, p: 1, hold: 0, next: 0, speed: 0, last: 0, token: 0,
  marks: [], samples: [], bench: [], baseline: 100, range: 'all', finalText: '', finalFacts: null,
  pinned: false, activeN: '', looping: false, scrubbing: false, viewW: 640, viewH: 260
};

function prefixD(samples, xLimit) {
  if (!samples.length || xLimit < samples[0].x) return '';
  let d = '';
  for (let i = 0; i < samples.length; i++) {
    const s = samples[i];
    if (i && s.x > xLimit) {
      const a = samples[i - 1];
      const f = (xLimit - a.x) / ((s.x - a.x) || 1);
      d += 'L' + xLimit.toFixed(1) + ',' + (a.y + (s.y - a.y) * f).toFixed(1);
      break;
    }
    d += (i ? 'L' : 'M') + s.x.toFixed(1) + ',' + s.y.toFixed(1);
    if (s.x >= xLimit) break;
  }
  return d;
}
function sampleAt(samples, xLimit) {
  if (!samples.length) return null;
  if (xLimit < samples[0].x - 0.4) return null;
  if (xLimit <= samples[0].x) return samples[0];
  for (let i = 1; i < samples.length; i++) {
    const b = samples[i];
    if (b.x >= xLimit) {
      const a = samples[i - 1];
      const f = (xLimit - a.x) / ((b.x - a.x) || 1);
      return { x: xLimit, y: a.y + (b.y - a.y) * f, t: f < 0.5 ? a.t : b.t, v: a.v + (b.v - a.v) * f };
    }
  }
  return samples[samples.length - 1];
}
function placeDot(el, s, viewW, viewH) {
  if (!el || !s) return;
  el.style.left = (s.x / viewW * 100) + '%';
  el.style.top = (s.y / viewH * 100) + '%';
  el.hidden = false;
}
function growSpark(path, samples, dot, benchPath, benchSamples) {
  const token = ++sparkTok.n;
  const dur = 4200;
  function apply(frac) {
    const x = samples[0].x + (samples[samples.length - 1].x - samples[0].x) * frac;
    path.setAttribute('d', prefixD(samples, x));
    if (benchPath) benchPath.setAttribute('d', prefixD(benchSamples || [], x));
    placeDot(dot, sampleAt(samples, x), 640, 76);
  }
  if (motionOff || samples.length < 2) { apply(1); return; }
  apply(0);
  const t0 = performance.now();
  function frame(now) {
    if (sparkTok.n !== token) return;
    const t = Math.min(1, (now - t0) / dur);
    apply(t);
    if (t < 1) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}

function setPlayIcon(playing) {
  const icon = $('#playIcon');
  const btn = $('#replayPlay');
  if (icon) icon.setAttribute('d', playing ? 'M7 5h4v14H7zM13 5h4v14h-4z' : 'M8 5v14l11-7z');
  if (btn) btn.setAttribute('aria-label', playing ? 'Pause replay' : 'Play replay');
}
function paintReplay(now) {
  const path = $('#chart path.line');
  const samples = replay.samples;
  if (!path || samples.length < 2) return;
  const x = samples[0].x + (samples[samples.length - 1].x - samples[0].x) * replay.p;
  path.setAttribute('d', prefixD(samples, x));
  const benchPath = $('#chart path.bench');
  if (benchPath) benchPath.setAttribute('d', prefixD(replay.bench, x));
  const viewW = replay.viewW || 640;
  const viewH = replay.viewH || 260;
  placeDot($('#chartDot'), sampleAt(samples, x), viewW, viewH);
  const benchDot = $('#benchDot');
  const bs = sampleAt(replay.bench, x);
  if (bs) placeDot(benchDot, bs, viewW, viewH);
  else if (benchDot) benchDot.hidden = true;
  const cross = $('#chart line.cross');
  if (cross) {
    const show = samples.length >= 2 && (replay.scrubbing || (!replay.playing && replay.p < 0.998));
    cross.setAttribute('x1', x.toFixed(1));
    cross.setAttribute('x2', x.toFixed(1));
    cross.setAttribute('visibility', show ? 'visible' : 'hidden');
  }
  replay.marks.forEach(m => {
    if (m.x > x + 0.4) { m.el.style.opacity = '0'; m.el.classList.remove('on'); return; }
    const age = m.born ? Math.min(1, ((now || performance.now()) - m.born) / 220) : 1;
    const on = replay.activeN !== '' && String(m.n) === String(replay.activeN);
    m.el.style.opacity = '1';
    const tip = m.el.querySelector('path');
    if (tip) tip.style.transform = 'scale(' + ((on ? 1.25 : 1) * (0.4 + 0.6 * age)).toFixed(3) + ')';
    m.el.classList.toggle('on', on);
  });
  const scrub = $('#scrub');
  if (scrub) {
    scrub.value = String(Math.round(replay.p * 1000));
    scrub.style.setProperty('--p', (replay.p * 100) + '%');
  }
  if (!replay.pinned) {
    const s = sampleAt(samples, x);
    if (s && replay.p < 0.999) renderPoint(pointFacts(s, bs && bs.v, replay.baseline, replay.range));
    else if (replay.finalFacts) renderPoint(replay.finalFacts);
    else renderPlain(replay.finalText);
  }
}
function replayFrame(now) {
  if (replay.token === 0) { replay.looping = false; return; }
  const alive = replay.playing || replay.marks.some(m => m.born && now - m.born < 240);
  if (!alive) { replay.looping = false; return; }
  requestAnimationFrame(replayFrame);
  if (replay.playing) {
    const dt = Math.min(now - replay.last, 100);
    replay.last = now;
    const sp = SPEEDS[replay.speed];
    if (replay.hold > 0) replay.hold = Math.max(0, replay.hold - dt * sp);
    else {
      const dur = replay.range === '1d' ? DAY_MS : replay.range === '1w' ? WEEK_MS : ALL_MS;
      let np = Math.min(1, replay.p + dt * sp / dur);
      const mk = replay.marks[replay.next];
      if (mk && replay.range !== 'all' && np >= mk.frac) {
        np = mk.frac;
        mk.born = now;
        replay.activeN = mk.n;
        replay.pinned = false;
        replay.next++;
        const nxt = replay.marks[replay.next];
        const close = nxt && (nxt.frac - mk.frac) < (replay.range === '1d' ? 0.012 : 0.004);
        replay.hold = close ? HOLD_CLOSE_MS : HOLD_MS;
      }
      replay.p = np;
      if (replay.p >= 1 && !replay.hold) {
        replay.playing = false;
        replay.activeN = '';
        setPlayIcon(false);
      }
    }
  }
  paintReplay(now);
}
function ensureLoop() {
  if (replay.looping) return;
  replay.looping = true;
  replay.last = performance.now();
  requestAnimationFrame(replayFrame);
}
function playReplay() {
  if (replay.p >= 1) {
    replay.p = 0; replay.hold = 0; replay.next = 0; replay.activeN = ''; replay.pinned = false;
    replay.marks.forEach(m => { m.born = 0; });
  }
  replay.playing = true;
  replay.last = performance.now();
  setPlayIcon(true);
  ensureLoop();
}
function pauseReplay() {
  replay.playing = false;
  setPlayIcon(false);
}
function armReplay(opts) {
  const token = ++replay.token;
  replay.playing = false;
  replay.hold = 0;
  replay.next = 0;
  replay.pinned = false;
  replay.activeN = '';
  replay.marks.forEach(m => { m.born = 0; });
  setPlayIcon(false);
  if (motionOff) {
    replay.p = 1;
    replay.marks.forEach(m => { m.born = 1; });
    if (replay.marks.length) replay.activeN = replay.marks[replay.marks.length - 1].n;
    paintReplay(performance.now());
    return;
  }
  replay.p = 0;
  paintReplay(performance.now());
  const delay = opts && opts.delay ? opts.delay : 0;
  setTimeout(() => {
    if (replay.token !== token || !chartOpen) return;
    playReplay();
  }, delay);
}

function pointFacts(s, benchV, baseline, kind) {
  const from = kind === 'all' ? 'the $100 start' : 'the open';
  const move = T.round2(Number(s.v) - Number(baseline));
  const flat = Math.abs(move) < 0.005;
  const delta = flat ? '$0.00 flat' : T.fmtDol(move, true);
  const when = dayLabel(String(s.t).slice(0, 10)) + ', ' + (T.fmtTime(s.t) || '') + ' ET';
  const value = T.fmtDol(s.v);
  let bench = null;
  if (Number.isFinite(Number(benchV))) {
    const bmove = T.round2(Number(benchV) - Number(baseline));
    const bdelta = Math.abs(bmove) < 0.005 ? '$0.00 flat' : T.fmtDol(bmove, true);
    const gap = T.round2(Number(s.v) - Number(benchV));
    let rel = 'About even.';
    if (gap >= 0.005) rel = 'Ahead of it by ' + T.fmtDol(gap) + '.';
    else if (gap <= -0.005) rel = 'Behind it by ' + T.fmtDol(Math.abs(gap)) + '.';
    bench = { value: T.fmtDol(Number(benchV)), delta: bdelta, rel };
  }
  let sentence = when + '. ' + value + ', ' + delta + ' from ' + from + '.';
  if (bench) sentence += ' S&P 500 ' + bench.value + ', ' + bench.delta + ' from ' + from + '. ' + bench.rel;
  return { when, value, delta, from, dir: flat ? 'flat' : (move > 0 ? 'up' : 'down'), bench, sentence };
}
function renderPlain(text) {
  const el = $('#readout');
  if (!el) return;
  el.className = 'readout';
  el.textContent = text || '';
}
function renderPoint(facts) {
  const el = $('#readout');
  if (!el || !facts) return;
  el.className = 'readout is-point';
  el.replaceChildren();
  const when = document.createElement('span');
  when.className = 'read-when';
  when.textContent = facts.when;
  const row = document.createElement('span');
  row.className = 'read-row';
  const val = document.createElement('span');
  val.className = 'read-val';
  val.textContent = facts.value;
  const delta = document.createElement('span');
  delta.className = 'read-delta ' + facts.dir;
  delta.textContent = facts.delta + ' from ' + facts.from;
  row.append(val, delta);
  el.append(when, row);
  if (facts.bench) {
    const bench = document.createElement('span');
    bench.className = 'read-bench';
    bench.textContent = 'S&P 500 ' + facts.bench.value + ' \u00b7 ' + facts.bench.delta + ' from ' + facts.from;
    const gap = document.createElement('span');
    const rel = facts.bench.rel.replace(/\.$/, '');
    gap.className = 'read-gap' + (rel.indexOf('Ahead') === 0 ? ' up' : rel.indexOf('Behind') === 0 ? ' down' : '');
    gap.textContent = rel;
    el.append(bench, gap);
  }
}
function benchSamples(pts, g, values) {
  const out = [];
  if (!values) return out;
  pts.forEach((p, i) => {
    if (!Number.isFinite(values[i])) return;
    out.push({ x: g.x(i), y: g.y(values[i]), t: p.t, v: values[i] });
  });
  return out.length >= 2 ? out : [];
}
function pathFrom(samples) {
  return samples.map((s, i) => (i ? 'L' : 'M') + s.x.toFixed(1) + ',' + s.y.toFixed(1)).join('');
}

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
    if ($('#sparkDot')) $('#sparkDot').hidden = true;
    if (life.caption) {
      $('#caption').hidden = false;
      $('#caption').textContent = life.caption;
    } else $('#caption').hidden = true;
  } else {
    svg.setAttribute('preserveAspectRatio', 'none');
    const rebased = T.rebaseBenchmark(pts, pts, base);
    const g = geometry(pts, base, w, h, rebased);
    const d = pathD(pts, g);
    const samples = pts.map((p, i) => ({ x: g.x(i), y: g.y(Number(p.v)), t: p.t, v: Number(p.v) }));
    const bSamples = benchSamples(pts, g, rebased);
    const bd = pathFrom(bSamples);
    $('#caption').hidden = true;
    if (d + bd !== sparkDrawn || !svg.querySelector('path.line')) {
      sparkDrawn = d + bd;
      svg.innerHTML = '<line class="base" x1="0" x2="640" y1="' + g.y0.toFixed(1) + '" y2="' + g.y0.toFixed(1) + '" stroke-dasharray="2 4" stroke-width="1" vector-effect="non-scaling-stroke"/>' +
        (bd ? '<path class="bench" d="' + bd + '" fill="none" stroke-width="1.25" stroke-linejoin="round" stroke-linecap="round" stroke-dasharray="4 3" vector-effect="non-scaling-stroke"/>' : '') +
        '<path class="line" d="' + d + '" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>';
      growSpark(svg.querySelector('path.line'), samples, $('#sparkDot'), svg.querySelector('path.bench'), bSamples);
    }
  }
  const end = rep.last ? dayLabel(rep.last.date) : 'the latest price';
  const start = rep.first ? dayLabel(rep.first.date) : 'the start';
  const verb = chartOpen ? 'Close the chart.' : 'Open the chart.';
  const from = Number.isFinite(rep.life.start) ? T.fmtDol(rep.life.start) : 'the start';
  const to = Number.isFinite(rep.life.current) ? T.fmtDol(rep.life.current) : 'the latest price';
  const cmp = EQ ? T.benchLine(EQ) : null;
  const versus = cmp ? ' Dashed line is the S&P 500. ' + cmp.text : '';
  btn.setAttribute('aria-label', 'Equity from ' + start + ' to ' + end + ', ' + from + ' to ' + to + '. Dotted line is the $100 start.' + versus + ' ' + verb);
}

function tradesIn(pack, dates) {
  const set = {};
  dates.forEach(d => { set[d] = true; });
  return (pack.trades || []).filter(t => set[t.date]);
}

let replayDelay = 0;
const Y_GUTTER = 64, X_GUTTER = 26, PAD_T = 14, PAD_R = 10;
function px(n) { return Number(n).toFixed(1); }
function chartChrome(g, yTicks, xTicks, h) {
  const f = g.frame;
  let html = '';
  yTicks.forEach(t => {
    const y = g.y(t.value);
    if (!t.baseline && Math.abs(y - g.y0) > 1.5) {
      html += '<line class="grid" x1="' + px(f.plotL) + '" x2="' + px(f.plotR) + '" y1="' + px(y) + '" y2="' + px(y) + '" stroke-width="1" vector-effect="non-scaling-stroke"/>';
    }
    html += '<text class="tick y' + (t.baseline ? ' base' : '') + '" x="' + px(f.plotL - 8) + '" y="' + px(y) + '" text-anchor="end" dominant-baseline="middle">' + esc(t.label) + '</text>';
  });
  html += '<line class="base" x1="' + px(f.plotL) + '" x2="' + px(f.plotR) + '" y1="' + px(g.y0) + '" y2="' + px(g.y0) + '" stroke-dasharray="3 5" stroke-width="1" vector-effect="non-scaling-stroke"/>';
  html += '<line class="cross" x1="0" x2="0" y1="' + px(f.plotT) + '" y2="' + px(f.plotB) + '" stroke-width="1" vector-effect="non-scaling-stroke" visibility="hidden"/>';
  xTicks.forEach(t => {
    html += '<text class="tick x" x="' + px(f.plotL + t.x) + '" y="' + px(h - 7) + '" text-anchor="middle">' + esc(t.label) + '</text>';
  });
  return html;
}
function drawChart() {
  if (!chartOpen || !EQ) return;
  const spec = T.rangePoints(EQ, range);
  let rebuilt = false;
  const svg = $('#chart');
  const rect = $('#chartBox').getBoundingClientRect();
  const w = Math.max(280, Math.round(rect.width || 640));
  const h = Math.max(200, Math.round(rect.height || 300));
  const frame = { plotL: Y_GUTTER, plotR: w - PAD_R, plotT: PAD_T, plotB: h - X_GUTTER, pad: 0.08, time: true };
  const pts = spec.points;
  const anchorMode = spec.kind === '1d' ? 'session' : 'window';
  const rebased = pts.length > 1 ? T.rebaseBenchmark(EQ.points || [], pts, spec.baseline, anchorMode) : null;
  const g = geometry(pts, spec.baseline, w, h, rebased, frame);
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
      marks += '<g class="mk" data-x="' + x.toFixed(1) + '" data-n="' + t.n + '" style="opacity:0"><circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="22" fill="transparent"/>' +
        '<circle class="ring" cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="6" fill="none" stroke="currentColor" stroke-width="1.5"/>' +
        '<path d="' + dAttr + '" fill="' + col + '"/></g>';
    });
  }
  if (pts.length < 2) {
    replay.samples = [];
    replay.bench = [];
    replay.finalFacts = null;
    chartDataKey = '';
    if ($('#benchDot')) $('#benchDot').hidden = true;
    svg.setAttribute('viewBox', '0 0 ' + w + ' ' + h);
    svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
    svg.innerHTML = '<circle cx="' + (w / 2) + '" cy="' + (h / 2) + '" r="5" fill="currentColor"/>';
    svg.setAttribute('aria-label', 'One price so far, ' + T.fmtDol(pts.length ? pts[0].v : spec.baseline) + '.');
  } else {
    svg.setAttribute('viewBox', '0 0 ' + w + ' ' + h);
    svg.setAttribute('preserveAspectRatio', 'none');
    const line = pathD(pts, g);
    const samples = pts.map((p, i) => ({ x: g.x(i), y: g.y(Number(p.v)), t: p.t, v: Number(p.v) }));
    const bSamples = benchSamples(pts, g, rebased);
    const benchD = pathFrom(bSamples);
    const yTicks = T.yAxisTicks(g.lo, g.hi, Number(spec.baseline), frame.plotB - frame.plotT);
    const xTicks = T.xAxisTicks(pts, spec.kind, frame.plotR - frame.plotL);
    const dataKey = [spec.kind, pts.length, pts[0].t, pts[pts.length - 1].t, pts[pts.length - 1].v, rebased ? 1 : 0].join('|');
    const sig = dataKey + '|' + w + 'x' + h + '|' + yTicks.length + '|' + xTicks.length;
    const rebuild = sig !== chartDrawn || !svg.querySelector('path.line');
    if (rebuild) {
      const keep = dataKey === chartDataKey && replay.samples.length > 1;
      const keptP = replay.p;
      const keptPlaying = replay.playing;
      const oldMarks = replay.marks.slice();
      chartDrawn = sig;
      chartDataKey = dataKey;
      svg.innerHTML = chartChrome(g, yTicks, xTicks, h) +
        (benchD ? '<path class="bench" d="' + benchD + '" fill="none" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round" stroke-dasharray="4 3" vector-effect="non-scaling-stroke"/>' : '') +
        '<path class="line" d="' + line + '" fill="none" stroke="currentColor" stroke-width="2.25" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>' + marks;
      replay.samples = samples;
      replay.bench = bSamples;
      replay.baseline = Number(spec.baseline);
      replay.range = range;
      replay.viewW = w;
      replay.viewH = h;
      const span = samples[samples.length - 1].x - samples[0].x || 1;
      replay.marks = [...svg.querySelectorAll('g.mk')].map(el => {
        const x = Number(el.getAttribute('data-x'));
        const prev = oldMarks.find(o => String(o.n) === String(el.getAttribute('data-n')));
        return {
          el: el,
          n: el.getAttribute('data-n'),
          x: x,
          frac: (x - samples[0].x) / span,
          born: keep && prev ? prev.born : 0
        };
      }).sort((a, b) => a.x - b.x);
      if (keep) {
        replay.p = keptP;
        replay.playing = keptPlaying;
        paintReplay(performance.now());
        if (keptPlaying) ensureLoop();
      } else rebuilt = true;
    }
    const baseWord = spec.kind === 'all' ? 'Dotted line is the $100 start.' : 'Dotted line is the open of this view, ' + T.fmtDol(spec.baseline) + '.';
    const sameStart = spec.kind === '1d' && bSamples.length >= 2 ? ' It starts with the account at the first price of the day.' : '';
    const versus = bSamples.length >= 2
      ? ' Dashed line is the S&P 500, from ' + T.fmtDol(bSamples[0].v) + ' to ' + T.fmtDol(bSamples[bSamples.length - 1].v) + ', on the same scale.' + sameStart
      : '';
    svg.setAttribute('aria-label', 'Account value, ' + pts.length + ' prices, from ' + T.fmtDol(pts[0].v) + ' to ' + T.fmtDol(pts[pts.length - 1].v) + '. ' + baseWord + versus);
  }
  const last = pts[pts.length - 1];
  const first = pts[0];
  let dir = 'flat';
  if (last && first && replay.samples.length) {
    const move = T.round2(Number(last.v) - Number(spec.baseline));
    dir = Math.abs(move) < 0.005 ? 'flat' : (move > 0 ? 'up' : 'down');
    svg.style.color = dir === 'flat' ? 'var(--ink)' : dir === 'up' ? 'var(--up)' : 'var(--down)';
    const end = replay.samples[replay.samples.length - 1];
    const endB = sampleAt(replay.bench, end.x);
    replay.finalFacts = pointFacts(end, endB && endB.v, spec.baseline, spec.kind);
    replay.finalText = replay.finalFacts.sentence;
  } else if (last && first) {
    const move = T.round2(Number(last.v) - Number(spec.baseline));
    dir = Math.abs(move) < 0.005 ? 'flat' : (move > 0 ? 'up' : 'down');
    svg.style.color = dir === 'flat' ? 'var(--ink)' : dir === 'up' ? 'var(--up)' : 'var(--down)';
    const from = spec.kind === 'all' ? 'the $100 start' : 'the open';
    const bit = dir === 'flat' ? '$0.00 flat from ' + from : T.fmtDol(move, true) + ' from ' + from;
    replay.finalFacts = null;
    replay.finalText = dayLabel(last.t.slice(0, 10)) + ', ' + (T.fmtTime(last.t) || '') + ' ET. ' + T.fmtDol(last.v) + ', ' + bit + '.';
  } else {
    replay.finalFacts = null;
    replay.finalText = 'No prices in this range.';
  }
  const panel = $('#chartPanel');
  if (panel) {
    panel.classList.toggle('up', dir === 'up');
    panel.classList.toggle('down', dir === 'down');
  }
  const legend = $('#legend');
  if (legend) legend.hidden = replay.bench.length < 2;
  if (rebuilt) armReplay({ delay: replayDelay });
  else if (!replay.playing && !replay.pinned) {
    if (replay.finalFacts) renderPoint(replay.finalFacts);
    else renderPlain(replay.finalText);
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
    let spyRow = '';
    if (rebased) {
      let lastB = null;
      for (let i = rebased.length - 1; i >= 0; i--) if (Number.isFinite(rebased[i])) { lastB = rebased[i]; break; }
      if (lastB != null) {
        const gap = T.round2(lastB - Number(spec.baseline));
        const bit = Math.abs(gap) < 0.005 ? '$0.00 flat' : T.fmtDol(gap, true);
        spyRow = rowPair('S&P 500', T.fmtDol(T.round2(lastB)) + ', ' + bit);
      }
    }
    table.innerHTML = '<caption class="sr">Dec 1 session prices</caption><tbody>' +
      rowPair('Open', T.fmtDol(d.open)) + rowPair('High', T.fmtDol(hi)) + rowPair('Low', T.fmtDol(lo)) + rowPair('Last', T.fmtDol(d.close)) + spyRow + '</tbody>';
    table.querySelector('caption').textContent = dayLabel(d.date) + ' prices';
  } else {
    const days = spec.kind === '1w' ? spec.days : EQ.daily;
    const benchByDay = {};
    if (rebased) pts.forEach((p, i) => { if (Number.isFinite(rebased[i])) benchByDay[p.t.slice(0, 10)] = rebased[i]; });
    const spyHead = rebased ? '<th class="num">S&P 500</th>' : '';
    table.innerHTML = '<caption class="sr">Daily closes</caption><thead><tr><th>Session</th><th class="num">Close</th><th class="num">Change</th>' + spyHead + '</tr></thead><tbody>' +
      days.map(d => {
        const ch = T.round2(Number(d.close) - Number(d.open));
        const cls = Math.abs(ch) < 0.005 ? '' : (ch > 0 ? 'up' : 'down');
        const txt = Math.abs(ch) < 0.005 ? '$0.00 flat' : T.fmtDol(ch, true);
        const spy = rebased ? '<td class="num">' + (benchByDay[d.date] != null ? T.fmtDol(T.round2(benchByDay[d.date])) : '\u2014') + '</td>' : '';
        return '<tr><td>' + esc(dayLabel(d.date)) + '</td><td class="num">' + T.fmtDol(d.close) + '</td><td class="num ' + cls + '">' + txt + '</td>' + spy + '</tr>';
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
  const bench = T.benchLine(EQ);
  const benchEl = $('#benchLine');
  if (benchEl) {
    benchEl.replaceChildren();
    benchEl.hidden = !bench;
    if (bench) {
      const spy = document.createElement('span');
      spy.textContent = bench.spySentence;
      const gap = document.createElement('span');
      gap.textContent = bench.gapSentence;
      benchEl.append(spy, gap);
    }
  }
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
  const versus = bench ? ' ' + bench.text : '';
  $('#live').textContent = T.pageTitle(rep) + '. ' + session.text + '. ' + life.text + '.' + versus + ' ' + status.sentence + ' ' + status.updated + '.';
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
  if (chartOpen) { chartDrawn = ''; chartDataKey = ''; replayDelay = 600; }
  else { replay.playing = false; replay.token++; setPlayIcon(false); }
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
  chartDrawn = '';
  chartDataKey = '';
  replayDelay = 0;
  document.querySelectorAll('#chartPanel .seg button').forEach(x => x.setAttribute('aria-pressed', x === b ? 'true' : 'false'));
  drawChart();
}));
function showTrade(n) {
  const t = tradeByN(Number(n));
  if (!t) return;
  renderPlain((t.side === 'buy' ? 'Bought ' : 'Sold ') + t.symbol + ' at ' + T.fmtTime(t.time) + ' ET. ' + (t.why || ''));
  document.querySelectorAll('#chartTrades button').forEach(b => b.classList.toggle('on', b.getAttribute('data-n') === String(n)));
}
function seekTrade(n) {
  const m = replay.marks.find(mk => String(mk.n) === String(n));
  if (!m) { showTrade(n); return; }
  pauseReplay();
  replay.hold = 0;
  replay.p = m.frac;
  replay.next = replay.marks.indexOf(m) + 1;
  replay.activeN = m.n;
  replay.pinned = true;
  if (!m.born) m.born = performance.now();
  paintReplay(performance.now());
  showTrade(n);
}
const gesture = { id: null, x: 0, y: 0, lock: '', drag: false, suppress: false };
function chartPointerX(clientX) {
  const box = $('#chart').getBoundingClientRect();
  if (!box.width) return null;
  return ((clientX - box.left) / box.width) * (replay.viewW || box.width);
}
function setPlayhead(px) {
  const samples = replay.samples;
  if (samples.length < 2 || px == null) return;
  const span = samples[samples.length - 1].x - samples[0].x || 1;
  replay.hold = 0;
  replay.p = Math.min(1, Math.max(0, (px - samples[0].x) / span));
  replay.next = replay.marks.findIndex(m => m.frac > replay.p + 1e-6);
  if (replay.next < 0) replay.next = replay.marks.length;
  paintReplay(performance.now());
}
const chartBox = $('#chartBox');
chartBox.addEventListener('pointerdown', e => {
  if (e.pointerType === 'mouse') return;
  if (replay.samples.length < 2) return;
  gesture.id = e.pointerId;
  gesture.x = e.clientX;
  gesture.y = e.clientY;
  gesture.lock = '';
  gesture.drag = false;
});
chartBox.addEventListener('pointermove', e => {
  if (!e.pointerType || e.pointerType === 'mouse') {
    if (replay.playing || replay.pinned || replay.samples.length < 2) return;
    replay.activeN = '';
    setPlayhead(chartPointerX(e.clientX));
    return;
  }
  if (gesture.id !== e.pointerId) return;
  const dx = e.clientX - gesture.x;
  const dy = e.clientY - gesture.y;
  if (!gesture.lock) {
    if (Math.hypot(dx, dy) < 8) return;
    if (Math.abs(dy) >= Math.abs(dx)) { gesture.id = null; return; }
    gesture.lock = 'x';
    gesture.drag = true;
    chartBox.classList.add('is-scrubbing');
    try { chartBox.setPointerCapture(e.pointerId); } catch (err) { /* untrusted */ }
    pauseReplay();
    replay.pinned = false;
    replay.activeN = '';
    replay.scrubbing = true;
  }
  if (gesture.lock === 'x' && e.cancelable) e.preventDefault();
  if (gesture.lock === 'x') setPlayhead(chartPointerX(e.clientX));
}, { passive: false });
function endGesture(e) {
  if (gesture.id !== e.pointerId) return;
  const dragged = gesture.drag;
  const tapped = !gesture.lock;
  gesture.id = null;
  gesture.lock = '';
  gesture.drag = false;
  replay.scrubbing = false;
  chartBox.classList.remove('is-scrubbing');
  if (dragged) gesture.suppress = true;
  if (tapped && replay.samples.length > 1) {
    pauseReplay();
    replay.pinned = false;
    replay.activeN = '';
    setPlayhead(chartPointerX(e.clientX));
  } else paintReplay(performance.now());
}
chartBox.addEventListener('pointerup', endGesture);
chartBox.addEventListener('pointercancel', endGesture);
chartBox.addEventListener('touchmove', e => {
  if (gesture.lock === 'x' && e.cancelable) e.preventDefault();
}, { passive: false });
$('#chart').addEventListener('click', e => {
  if (gesture.suppress) { gesture.suppress = false; return; }
  if (!PACK) return;
  const svg = $('#chart');
  const box = svg.getBoundingClientRect();
  const x = e.clientX - box.left, y = e.clientY - box.top;
  const viewW = replay.viewW || box.width;
  const viewH = replay.viewH || box.height;
  let best = null, bd = 28;
  replay.marks.forEach(m => {
    if (m.frac > replay.p + 0.002) return;
    const sx = (m.x / viewW) * box.width;
    const sy = (Number(m.el.querySelector('circle').getAttribute('cy')) / viewH) * box.height;
    const d = Math.hypot(sx - x, sy - y);
    if (d < bd) { bd = d; best = m; }
  });
  if (best) seekTrade(best.n);
});
const chartTrades = $('#chartTrades');
if (chartTrades) chartTrades.addEventListener('click', e => {
  const b = e.target.closest('[data-n]');
  if (b) seekTrade(b.getAttribute('data-n'));
});
$('#replayPlay').addEventListener('click', () => { if (replay.playing) pauseReplay(); else playReplay(); });
$('#replaySpeed').addEventListener('click', () => {
  replay.speed = (replay.speed + 1) % SPEEDS.length;
  $('#replaySpeed').textContent = SPEEDS[replay.speed] + '\u00d7';
});
$('#scrub').addEventListener('input', e => {
  pauseReplay();
  replay.pinned = false;
  replay.hold = 0;
  replay.p = Number(e.target.value) / 1000;
  replay.next = replay.marks.findIndex(m => m.frac > replay.p + 1e-6);
  if (replay.next < 0) replay.next = replay.marks.length;
  replay.activeN = '';
  paintReplay(performance.now());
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

let chartResize = 0;
if (window.ResizeObserver && chartBox) {
  const ro = new ResizeObserver(() => {
    cancelAnimationFrame(chartResize);
    chartResize = requestAnimationFrame(() => { if (chartOpen) drawChart(); });
  });
  ro.observe(chartBox);
}

refresh(true);
})();
