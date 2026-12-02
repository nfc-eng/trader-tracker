const assert = require('assert');
const fs = require('fs');
const T = require('../logic');

const equity = JSON.parse(fs.readFileSync('data/equity.json', 'utf8'));
const trades = JSON.parse(fs.readFileSync('data/trades.json', 'utf8'));

function at(iso) { return new Date(iso); }

const evening = T.report(equity, at('2026-12-02T01:00:00Z'));
assert.strictEqual(evening.et.iso, '2026-12-01');
assert.strictEqual(evening.sessionLabel, 'Today');
assert.strictEqual(evening.life.current, 106.01);
assert.strictEqual(evening.life.pnl, 6.01);
assert.strictEqual(evening.life.pct, 6.01);
assert.strictEqual(evening.ch.pnl, 2.42);
assert.strictEqual(evening.ch.pct, 2.34);
assert.strictEqual(evening.dot, 'closed');
assert.strictEqual(T.sessionLine(evening).text, 'Today +$2.42 (+2.34%)');
assert.strictEqual(T.lifeLine(evening).text, 'Since Nov 16 +$6.01 (+6.01%)');
assert.strictEqual(T.pageTitle(evening), 'Teeter: up 6.0% on $100');
assert.strictEqual(T.statusLine(evening, [], trades.trades).sentence, 'Market closed. Back at 7:00 am ET.');
assert.strictEqual(evening.ch.pnl, T.round2(evening.ch.close - evening.ch.open));
assert.strictEqual(evening.life.pnl, T.round2(evening.life.current - equity.starting_capital));

const wedMorning = T.report(equity, at('2026-12-02T15:00:00Z'));
assert.strictEqual(wedMorning.et.iso, '2026-12-02');
assert.strictEqual(wedMorning.sessionLabel, 'Last session (Tue)');
assert.strictEqual(wedMorning.stale, true);
assert.strictEqual(T.sessionLine(wedMorning).text, 'Last session (Tue) +$2.42 (+2.34%)');
assert.strictEqual(T.statusLine(wedMorning, [], trades.trades).sentence, 'No new prices since 3:58 pm ET.');

const sunday = T.report(equity, at('2026-12-06T18:00:00Z'));
assert.strictEqual(sunday.dot, 'closed');
assert.strictEqual(T.statusLine(sunday, [], []).sentence, 'Market closed. Back Monday at 7:00 am ET.');

const beforeOpen = T.report(equity, at('2026-12-02T11:30:00Z'));
assert.strictEqual(beforeOpen.et.iso, '2026-12-02');
assert.strictEqual(beforeOpen.et.minutes < 7 * 60, true);
assert.strictEqual(T.sessionLine(beforeOpen).text, 'Last session (Tue) +$2.42 (+2.34%)');
assert.strictEqual(T.statusLine(beforeOpen, [], []).sentence, 'Market closed. Back at 7:00 am ET.');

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
assert.strictEqual(T.sessionLine(flat).text, '$0.00 flat today');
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
assert.strictEqual(T.sessionLine(first).text, '$0.00 flat today');

const downEq = JSON.parse(JSON.stringify(equity));
downEq.points = downEq.points.map(p => ({ t: p.t, v: p.v }));
const lastDay = downEq.daily[downEq.daily.length - 1].date;
downEq.points.forEach(p => { if (p.t.slice(0, 10) === lastDay) p.v = 102.2; });
downEq.points[downEq.points.length - 1].v = 102.2;
downEq.current_value = 102.2;
const down = T.report(downEq, at('2026-12-02T01:00:00Z'));
assert.ok(down.ch.pnl < 0);
assert.strictEqual(T.sessionLine(down).dir, 'down');
assert.ok(T.sessionLine(down).text.startsWith('Today \u2212$'));
assert.ok(down.life.pnl > 0);

const fri = T.report(equity, at('2026-12-05T02:00:00Z'));
assert.strictEqual(fri.et.dowName, 'Fri');
assert.ok(fri.et.minutes >= 16 * 60);
assert.strictEqual(T.statusLine(fri, [], []).sentence, 'Market closed. Back Monday at 7:00 am ET.');
assert.strictEqual(T.sessionLine(fri).text.startsWith('Last session (Tue)'), true);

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

console.log('session tests ok');
console.log(T.pageTitle(evening));
console.log(T.sessionLine(evening).text);
console.log(T.lifeLine(evening).text);
console.log(doing.sentences.join(' '));
