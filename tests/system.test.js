/* data/system.json is the public architecture page.
   Daily retro: edit that file only. Keep schema_version at 1 until a field
   is renamed or removed. Adding a field is fine. The page ignores unknown keys.

   Top level
     schema_version          number, currently 1
     last_updated            "YYYY-MM-DD"
     title, summary          strings, shown at the top
     changelog_note          string, under Changes
     sections                data_sources, signals, backtesting, runtime
     changelog               newest first

   Each section: title, nav, last_updated, summary, then:
     data_sources.items[]    name, cadence, detail
     signals.layers[]        name, status, status_label, detail, points[{name, detail}]
     signals.score           name, detail, groups[{name, detail, modules[{name, role}]}]
     signals.rules[]         name, status, status_label, lines[]
     signals.risks[]         name, detail
     backtesting.archive     detail, sessions_15m, sessions_daily
     backtesting.slippage_bp numbers, basis points
     backtesting.regimes     strings
     backtesting.methods[]   name, detail
     backtesting.evidence[]  name, result (pass|fail|watch|gap), detail
     backtesting.gaps[]      name, detail
     runtime.loops[]         name, window, note, primary, steps[{name, detail}]
                             the first loop is the 5-minute path

   changelog[]               date, title, detail, status, status_label
   status                    live | watch | pending | off
*/
const assert = require('assert');
const fs = require('fs');

const raw = fs.readFileSync('data/system.json', 'utf8');
const system = JSON.parse(raw);
const page = fs.readFileSync('system.html', 'utf8');
const script = fs.readFileSync('system.js', 'utf8');
const css = fs.readFileSync('system.css', 'utf8');
const index = fs.readFileSync('index.html', 'utf8');
const DATE = /^\d{4}-\d{2}-\d{2}$/;

assert.strictEqual(system.schema_version, 1);
assert.ok(DATE.test(system.last_updated));
assert.strictEqual(system.last_updated, '2026-12-17');
assert.ok(system.title && system.summary && system.changelog_note);

const sections = system.sections;
['data_sources', 'signals', 'backtesting', 'runtime'].forEach(function (key) {
  const block = sections[key];
  assert.ok(block, key);
  assert.ok(block.title && block.summary, key);
  assert.ok(DATE.test(block.last_updated), key);
  assert.strictEqual(block.last_updated, '2026-12-17', key);
});

assert.ok(Array.isArray(sections.data_sources.items));
assert.ok(sections.data_sources.items.length >= 8);
sections.data_sources.items.forEach(function (item) {
  assert.ok(item.name && item.detail && item.cadence);
});
const sourceNames = sections.data_sources.items.map(function (item) { return item.name; }).join(' ');
assert.ok(/Robinhood/.test(sourceNames));
assert.ok(/Yahoo/.test(sourceNames));
assert.ok(/Cboe/.test(sourceNames));
assert.ok(/FRED/.test(sourceNames));

const signals = sections.signals;
assert.strictEqual(signals.layers.length, 2);
assert.strictEqual(signals.layers[0].status, 'off');
assert.strictEqual(signals.layers[1].status, 'live');
assert.ok(/95%/.test(signals.layers[1].detail));
assert.ok(signals.score.groups.length >= 3);
const roles = JSON.stringify(signals.score);
assert.ok(/15-minute trend/.test(roles));
assert.ok(/Research brief/.test(roles));
assert.ok(/does not vote/.test(roles));

function rule(name) {
  const found = signals.rules.find(function (item) { return item.name === name; });
  assert.ok(found, name);
  return found.lines.join(' ');
}
assert.ok(/0\.28/.test(rule('Entry threshold')) && /0\.35/.test(rule('Entry threshold')));
assert.strictEqual(signals.rules.find(function (item) { return item.name === 'Entry threshold'; }).status, 'pending');
assert.ok(/0\.05/.test(rule('Entry confirmation')) && /10–30/.test(rule('Entry confirmation')));
assert.strictEqual(signals.rules.find(function (item) { return item.name === 'Entry confirmation'; }).status, 'live');
assert.ok(/90 minutes/.test(rule('90-minute opening gap block')) && /1%/.test(rule('90-minute opening gap block')));
assert.ok(/2:30 pm ET/.test(rule('90-minute late-day entry cutoff')) && /12:30 pm MT/.test(rule('90-minute late-day entry cutoff')));
assert.ok(/−0\.20/.test(rule('Exit hold band')) && /±0\.10/.test(rule('Exit hold band')));
assert.ok(/2\.0%/.test(rule('Winner-confirmed scaling')) && /0\.40/.test(rule('Winner-confirmed scaling')) && /85%/.test(rule('Winner-confirmed scaling')));
assert.ok(/1\.5%/.test(rule('Stop, sell-stop, and cooldown')) && /30 minutes/.test(rule('Stop, sell-stop, and cooldown')));
assert.ok(/once per position/.test(rule('Take-profit trim')));
assert.ok(/3:50 pm ET/.test(rule('End-of-day flatten')));
assert.ok(/0\.35/.test(rule('Premarket')) && /whole share/.test(rule('Premarket')));
assert.ok(signals.risks.some(function (risk) { return /95%/.test(risk.detail); }));
assert.ok(signals.risks.some(function (risk) { return /three losing/i.test(risk.detail); }));

const back = sections.backtesting;
assert.strictEqual(back.archive.sessions_15m, 76);
assert.strictEqual(back.archive.sessions_daily, 769);
assert.deepStrictEqual(back.slippage_bp, [3, 7, 10, 15]);
assert.deepStrictEqual(back.regimes, ['Up trend', 'Down trend', 'Chop']);
assert.ok(back.methods.length >= 3);
assert.ok(back.evidence.length >= 4);
back.evidence.forEach(function (item) {
  assert.ok(['pass', 'fail', 'watch', 'gap'].indexOf(item.result) >= 0, item.name);
  assert.ok(item.name && item.detail);
});
assert.ok(back.gaps.length >= 3);
const gapText = back.gaps.map(function (gap) { return gap.name + ' ' + gap.detail; }).join(' ');
assert.ok(/walk-forward/i.test(gapText));
assert.ok(/next open/i.test(gapText) || /intrabar/i.test(gapText));
assert.ok(/minute/i.test(gapText));

const steps = sections.runtime.loops[0].steps.map(function (step) { return step.name; });
assert.deepStrictEqual(steps, [
  'Stop check',
  'Broker snapshot & quote pull',
  'Market, macro & news ingest',
  'Signal engine',
  'Safety check & broker preview',
  'Execution',
  'Logging & broker sell-stop'
]);
assert.ok(/7:00 am/.test(sections.runtime.loops[0].window));
assert.strictEqual(sections.runtime.loops[0].primary, true);
assert.ok(sections.runtime.loops.length >= 3);

const seed = [
  ['2026-12-17', 'Winner-confirmed scaling', 'watch', ['16.01', '16.33', '2.0', '0.40']],
  ['2026-12-17', '90-minute late-day entry cutoff', 'watch', ['11.22', '16.33', '2:30', '12:30']],
  ['2026-12-17', 'Wider exit hold band', 'watch', ['10.31', '10.68', '0.20', '3.03']],
  ['2026-12-16', '90-minute opening gap block', 'live', ['3.88', '9.34', '3.31']],
  ['2026-12-04', 'Lower regular-session entry threshold', 'pending', ['0.35', '0.28', '5.41', '8.07']],
  ['2026-12-02', 'Entry confirmation', 'live', ['0.05', '3.03', '4.62']],
  ['2026-11-25', 'Single take-profit trim per position', 'live', ['3.44', '0.31']]
];
assert.ok(Array.isArray(system.changelog));
let cursor = 0;
system.changelog.forEach(function (entry, i) {
  assert.ok(DATE.test(entry.date), entry.title);
  assert.ok(entry.title && entry.detail && entry.status_label);
  assert.ok(['live', 'watch', 'pending', 'off'].indexOf(entry.status) >= 0, entry.title);
  if (i > 0) assert.ok(entry.date <= system.changelog[i - 1].date, entry.title);
});
seed.forEach(function (row) {
  const entry = system.changelog.find(function (item) { return item.title === row[1]; });
  assert.ok(entry, row[1]);
  assert.strictEqual(entry.date, row[0]);
  assert.strictEqual(entry.status, row[2]);
  row[3].forEach(function (bit) { assert.ok(entry.detail.indexOf(bit) >= 0, row[1] + ' ' + bit); });
  const at = system.changelog.indexOf(entry);
  assert.ok(at >= cursor, row[1]);
  cursor = at;
});

assert.strictEqual(/\$\s?\d/.test(raw), false, 'dollar amount in system.json');
[raw, page, script, css].forEach(function (blob, i) {
  assert.strictEqual(/\bNicholas\b/i.test(blob), false, 'name ' + i);
  assert.strictEqual(/guard\.py/i.test(blob), false, 'guard ' + i);
  assert.strictEqual(/\/workspace\b/.test(blob), false, 'path ' + i);
  assert.strictEqual(/buying[_ ]?power|account[_ ]?number|\bref_id\b|\binstrument\b/i.test(blob), false, 'broker ' + i);
  assert.strictEqual(/\bdeposits?\b/i.test(blob), false, 'deposit ' + i);
  assert.strictEqual(/cash\W{0,3}\$?\d/i.test(blob), false, 'cash ' + i);
  assert.strictEqual(/\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/i.test(blob), false, 'uuid ' + i);
  assert.strictEqual(/\bstartup\b/i.test(blob), false, 'startup ' + i);
});

assert.ok(page.indexOf('app.js') === -1);
assert.ok(page.indexOf('logic.js') === -1);
assert.ok(page.indexOf('/system.js') >= 0);
assert.ok(page.indexOf('/system.css') >= 0);
assert.ok(page.indexOf('/style.css') >= 0);
assert.ok(page.indexOf('href="/"') >= 0);
assert.ok(page.indexOf('aria-current="page"') >= 0);
assert.ok(index.indexOf('href="/system"') >= 0);
assert.ok(index.indexOf('aria-current="page"') >= 0);
assert.ok(index.indexOf('/app.js') >= 0);
assert.strictEqual(fs.readFileSync('app.js', 'utf8').indexOf('system.json'), -1);
assert.strictEqual(script.indexOf('0.28'), -1);
assert.ok(script.indexOf('/data/system.json') >= 0);

console.log('system tests ok');
