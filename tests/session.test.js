const assert = require('assert');
const fs = require('fs');
const T = require('../logic');

const equity = JSON.parse(fs.readFileSync('data/equity.json', 'utf8'));
const trades = JSON.parse(fs.readFileSync('data/trades.json', 'utf8'));

function at(iso) { return new Date(iso); }

const evening = T.report(equity, at('2026-12-02T01:00:00Z'));
assert.strictEqual(evening.et.iso, '2026-12-01');
assert.strictEqual(evening.sessionMode, 'today');
assert.strictEqual(evening.life.current, 106.01);
assert.strictEqual(evening.life.pnl, 6.01);
assert.strictEqual(evening.life.pct, 6.01);
assert.strictEqual(evening.ch.pnl, 2.42);
assert.strictEqual(evening.ch.pct, 2.34);
assert.strictEqual(evening.dot, 'closed');
assert.strictEqual(T.sessionLine(evening).text, 'Today, Tue Dec 1 +$2.42 (+2.3%)');
assert.strictEqual(T.sessionLine(evening, { baked: true }).text, 'Tue Dec 1 +$2.42 (+2.3%)');
assert.strictEqual(T.lifeLine(evening).text, 'Since Nov 16 +$6.01 (+6.0%)');
assert.strictEqual(T.pageTitle(evening), 'Teeter: up 6.0% on $100');
assert.strictEqual(T.statusLine(evening, []).sentence, 'Market closed. Holding cash. Back at 7:00 am ET.');
assert.strictEqual(T.statusLine(evening, []).updated, 'Updated Tue 3:58 pm ET');
assert.strictEqual(evening.ch.pnl, T.round2(evening.ch.close - evening.ch.open));
assert.strictEqual(evening.life.pnl, T.round2(evening.life.current - equity.starting_capital));

const wedMorning = T.report(equity, at('2026-12-02T15:00:00Z'));
assert.strictEqual(wedMorning.et.iso, '2026-12-02');
assert.strictEqual(wedMorning.stale, false);
assert.strictEqual(wedMorning.dot, 'neutral');
assert.strictEqual(T.sessionLine(wedMorning).text, 'Tue Dec 1 +$2.42 (+2.3%)');
assert.strictEqual(T.statusLine(wedMorning, []).sentence, "Market is open. Today's log comes after the close. Last update Tue 3:58 pm ET.");

const sunday = T.report(equity, at('2026-12-06T18:00:00Z'));
assert.strictEqual(sunday.dot, 'closed');
assert.strictEqual(T.statusLine(sunday, []).sentence, 'Market closed. Holding cash. Back Monday at 7:00 am ET.');

const beforeOpen = T.report(equity, at('2026-12-02T11:30:00Z'));
assert.strictEqual(beforeOpen.et.iso, '2026-12-02');
assert.strictEqual(beforeOpen.et.minutes < 7 * 60, true);
assert.strictEqual(T.sessionLine(beforeOpen).text, 'Tue Dec 1 +$2.42 (+2.3%)');
assert.strictEqual(T.statusLine(beforeOpen, []).sentence, 'Market closed. Holding cash. Back at 7:00 am ET.');

const flatEq = {
  starting_capital: 100,
  current_value: 100,
  as_of: '2026-12-01T15:58-05:00',
  daily: [{ date: '2026-12-01', open: 100, close: 100, high: 100, low: 100, pnl: 0, pnl_pct: 0, trades: 0 }],
  points: [
    { t: '2026-12-01T09:30-05:00', v: 100 },
    { t: '2026-12-01T15:58-05:00', v: 100 }
  ]
};
const flat = T.report(flatEq, at('2026-12-02T01:00:00Z'));
assert.strictEqual(T.sessionLine(flat).text, '$0.00 flat today, Tue Dec 1');
assert.strictEqual(T.sessionLine(flat).dir, 'flat');
assert.strictEqual(T.lifeLine(flat).text, '$0.00 flat since Dec 1');
assert.strictEqual(T.lifeLine(flat).dot, false);

const one = {
  starting_capital: 100,
  current_value: 100,
  as_of: '2026-11-16T09:37-05:00',
  daily: [{ date: '2026-11-16', open: 100, close: 100, high: 100, low: 100, pnl: 0, pnl_pct: 0, trades: 0 }],
  points: [{ t: '2026-11-16T09:37-05:00', v: 100 }]
};
const first = T.report(one, at('2026-11-16T15:00:00Z'));
assert.strictEqual(T.lifeLine(first).text, 'Started with $100.00 on Nov 16');
assert.strictEqual(T.lifeLine(first).dot, true);
assert.ok(!T.lifeLine(first).text.includes('0.0%'));
assert.strictEqual(T.sessionLine(first).text, '$0.00 flat today, Mon Nov 16');

const downEq = JSON.parse(JSON.stringify(equity));
downEq.points = downEq.points.map(p => ({ t: p.t, v: p.v }));
const lastDay = downEq.daily[downEq.daily.length - 1].date;
downEq.points.forEach(p => { if (p.t.slice(0, 10) === lastDay) p.v = 102.2; });
downEq.points[downEq.points.length - 1].v = 102.2;
downEq.current_value = 102.2;
const down = T.report(downEq, at('2026-12-02T01:00:00Z'));
assert.ok(down.ch.pnl < 0);
assert.strictEqual(T.sessionLine(down).dir, 'down');
assert.ok(T.sessionLine(down).text.startsWith('Today, Tue Dec 1 \u2212$'));
assert.ok(down.life.pnl > 0);

const fri = T.report(equity, at('2026-12-05T02:00:00Z'));
assert.strictEqual(fri.et.dowName, 'Fri');
assert.ok(fri.et.minutes >= 16 * 60);
assert.strictEqual(T.statusLine(fri, []).sentence, 'Market closed. Holding cash. Back Monday at 7:00 am ET.');
assert.strictEqual(T.sessionLine(fri).text, 'Tue Dec 1 +$2.42 (+2.3%)');

const doing = T.doingCopy(trades.open_positions, trades.trades, trades.round_trips);
assert.strictEqual(doing.sentences[0], 'The bot, MCP, holds no shares.');
assert.ok(doing.sentences[1].includes('TQQQ'));
assert.ok(doing.sentences[1].includes('2 fills'));
assert.ok(doing.sentences[2].includes('+$2.45'));
assert.ok(doing.quote.includes('End-of-day exit'));
assert.ok(!/startup|seamless|robust|cutting-edge|elevate/i.test(doing.sentences.join(' ')));

const notes = T.noteList(trades.news);
assert.ok(notes.length > 3);
assert.ok(notes[0].date >= notes[notes.length - 1].date);

const blob = fs.readFileSync('data/equity.json', 'utf8') + fs.readFileSync('data/trades.json', 'utf8');
assert.strictEqual(/\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/i.test(blob), false);
assert.strictEqual(/buying[_ ]power|account[_ ]number|pending deposit/i.test(blob), false);

const liveMorning = {
  starting_capital: 100,
  current_value: 101,
  as_of: '2026-12-02T10:00-05:00',
  daily: [{ date: '2026-12-02', open: 100, close: 101, high: 101, low: 100, pnl: 1, pnl_pct: 1, trades: 1 }],
  points: [
    { t: '2026-12-02T09:30-05:00', v: 100 },
    { t: '2026-12-02T10:00-05:00', v: 101 }
  ]
};
const staleNow = T.report(liveMorning, at('2026-12-02T16:00:00Z'));
assert.strictEqual(staleNow.stale, true);
assert.strictEqual(staleNow.dot, 'stale');
assert.strictEqual(T.statusLine(staleNow, []).sentence, 'No new prices since Wed 10 am ET.');
const freshNow = T.report(liveMorning, at('2026-12-02T15:10:00Z'));
assert.strictEqual(freshNow.dot, 'live');
assert.strictEqual(freshNow.stale, false);

const noAsOf = JSON.parse(JSON.stringify(liveMorning));
delete noAsOf.as_of;
const missing = T.report(noAsOf, at('2026-12-02T16:00:00Z'));
assert.strictEqual(T.statusLine(missing, []).sentence, 'No new prices since the last check.');

const empty = T.report({}, at('2026-12-02T16:00:00Z'));
assert.strictEqual(T.pageTitle(empty), 'Teeter');
assert.strictEqual(T.sessionLine(empty).text, 'No prices in the file yet');
assert.ok(!T.sessionLine(empty).text.includes('NaN'));
assert.ok(!T.pageTitle(empty).includes('NaN'));
const noStart = T.report({ points: [{ t: '2026-12-01T10:00-05:00', v: 10 }], daily: [] }, at('2026-12-02T16:00:00Z'));
assert.strictEqual(T.pageTitle(noStart), 'Teeter');

const monGap = T.report(equity, at('2026-12-07T15:00:00Z'));
assert.strictEqual(monGap.et.iso, '2026-12-07');
assert.strictEqual(monGap.et.dowName, 'Mon');
assert.strictEqual(monGap.gap, true);
assert.strictEqual(monGap.stale, true);
assert.strictEqual(monGap.dot, 'stale');
assert.strictEqual(T.statusLine(monGap, []).sentence, 'No new data since Tue Dec 1, 3:58 pm ET.');
const tueGap = T.report(equity, at('2026-12-08T15:00:00Z'));
assert.strictEqual(tueGap.et.dowName, 'Tue');
assert.strictEqual(tueGap.gap, true);
assert.strictEqual(T.statusLine(tueGap, []).sentence, 'No new data since Tue Dec 1, 3:58 pm ET.');
const pre = T.report(equity, at('2026-12-02T13:00:00Z'));
assert.strictEqual(pre.premarket, true);
assert.strictEqual(pre.dot, 'neutral');
assert.strictEqual(T.statusLine(pre, []).sentence, "Premarket. Today's log comes after the close.");
const dec1Sells = T.tradeEvents(trades.trades, '2026-12-01').filter(e => e.date === '2026-12-01' && e.side === 'sell' && e.money === '+$2.45');
assert.strictEqual(dec1Sells.length, 1);
assert.ok(dec1Sells[0].detail.includes('2 fills'));
assert.strictEqual(T.fmtPct(0.04), '+<0.1%');
assert.strictEqual(T.fmtPct(-0.04), '\u2212<0.1%');
assert.strictEqual(T.lifeLine(first).caption, '');

const events = T.recentEvents(trades.trades, '2026-12-02');
assert.strictEqual(events[0].side, 'sell');
assert.ok(events[0].detail.includes('2 fills'));
assert.strictEqual(events[0].money, '+$2.45');
assert.ok(events[0].when.startsWith('Tue '));
assert.strictEqual(events.filter(e => e.side === 'sell' && e.money === '+$2.45').length, 1);

const toy = {
  starting_capital: 100,
  points: [
    { t: '2026-11-16T09:37-05:00', v: 100, b: 200 },
    { t: '2026-11-16T15:00-05:00', v: 110, b: 210 },
    { t: '2026-11-17T10:00-05:00', v: 108, b: 220 }
  ]
};
assert.strictEqual(T.benchLine(toy).text, 'S&P 500 +$10.00 (+10.0%). Behind it by $2.00.');
const withDay = JSON.parse(JSON.stringify(toy));
withDay.points.push({ t: '2026-11-17T15:00-05:00', v: 109, b: 230 });
const dayPts = withDay.points.filter(p => p.t.slice(0, 10) === '2026-11-17');
const dayVals = T.rebaseBenchmark(withDay.points, dayPts, 110);
assert.ok(Math.abs(dayVals[0] - 110 * (220 / 210)) < 1e-6);
assert.ok(Math.abs(dayVals[1] - 110 * (230 / 210)) < 1e-6);
const week = T.benchSummary(toy.points, toy.points.slice(1), 110);
assert.strictEqual(week.text, 'S&P 500 +$11.00 (+10.0%). Behind it by $13.00.');
const ahead = JSON.parse(JSON.stringify(toy));
ahead.points[2].v = 112;
assert.strictEqual(T.benchLine(ahead).text, 'S&P 500 +$10.00 (+10.0%). Ahead of it by $2.00.');
const even = JSON.parse(JSON.stringify(toy));
even.points[2].v = 110;
assert.strictEqual(T.benchLine(even).text, 'S&P 500 +$10.00 (+10.0%). About even.');
assert.strictEqual(T.benchLine({ starting_capital: 100, points: [{ t: '2026-11-16T09:37-05:00', v: 100, b: 5 }] }), null);
assert.strictEqual(T.benchLine({}), null);
const gapPts = [
  { t: '2026-11-16T09:37-05:00', v: 100, b: 200 },
  { t: '2026-11-16T12:00-05:00', v: 101 },
  { t: '2026-11-16T15:00-05:00', v: 103, b: 206 }
];
const gapped = T.rebaseBenchmark(gapPts, gapPts, 100);
assert.strictEqual(gapped[1], null);
assert.ok(Math.abs(gapped[2] - 103) < 1e-9);
const stripped = JSON.parse(JSON.stringify(equity));
stripped.points.forEach(p => { delete p.b; });
delete stripped.benchmark;
assert.strictEqual(T.benchLine(stripped), null);
assert.strictEqual(T.lifeLine(T.report(stripped, at('2026-12-02T01:00:00Z'))).text, 'Since Nov 16 +$6.01 (+6.0%)');
if (equity.points.some(p => Number.isFinite(p.b))) {
  const line = T.benchLine(equity);
  assert.ok(line && line.text.indexOf('S&P 500 ') === 0);
  assert.ok(/Ahead of it by|Behind it by|About even/.test(line.text));
}

console.log('session tests ok');
console.log(T.pageTitle(evening));
console.log(T.sessionLine(evening).text);
console.log(T.lifeLine(evening).text);
console.log(doing.sentences.join(' '));
