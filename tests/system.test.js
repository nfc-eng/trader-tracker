/* data/system.json is the public /system page, written in plain English.
   docs/SYSTEM_TECHNICAL.md is the exact specification (thresholds, module
   names, basis points, archive counts, loop steps). Daily retro edits both.
   Keep schema_version at 1 until a field is renamed or removed. Adding a
   field is fine. The page ignores unknown keys.

   Top level
     schema_version          number, currently 1
     last_updated            "YYYY-MM-DD"
     title, summary          strings, shown at the top
     holds[]                 name, detail — TQQQ, SQQQ, cash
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
     backtesting.slippage_bp numbers, basis points (the page shows them as percents)
     backtesting.regimes     strings
     backtesting.methods[]   name, detail
     backtesting.evidence[]  name, result (pass|fail|watch|gap), detail
     backtesting.gaps[]      name, detail
     runtime.loops[]         name, window, note, primary, steps[{name, detail}]
                             the first loop is the 5-minute path
                             (six public steps; the spec keeps the original seven)

   changelog[]               date, title, detail, status, status_label
   status                    live | watch | pending | off

   Public files must not contain account numbers, order or instrument ids,
   cash or buying power, workspace paths, or broker-safety script internals.
   The same checks cover docs/SYSTEM_TECHNICAL.md.
*/
const assert = require('assert');
const fs = require('fs');

const raw = fs.readFileSync('data/system.json', 'utf8');
const system = JSON.parse(raw);
const page = fs.readFileSync('system.html', 'utf8');
const script = fs.readFileSync('system.js', 'utf8');
const css = fs.readFileSync('system.css', 'utf8');
const index = fs.readFileSync('index.html', 'utf8');
const spec = fs.readFileSync('docs/SYSTEM_TECHNICAL.md', 'utf8');
const DATE = /^\d{4}-\d{2}-\d{2}$/;

assert.strictEqual(system.schema_version, 1);
assert.ok(DATE.test(system.last_updated));
assert.strictEqual(system.last_updated, '2026-12-17');
assert.ok(system.title && system.summary && system.changelog_note);
assert.ok(/TQQQ/.test(system.summary) && /SQQQ/.test(system.summary) && /cash/i.test(system.summary));
assert.deepStrictEqual(system.holds.map(function (item) { return item.name; }), ['TQQQ', 'SQQQ', 'Cash']);
system.holds.forEach(function (item) { assert.ok(item.detail); });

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
assert.ok(/cash/i.test(signals.layers[0].detail));
assert.ok(signals.score.groups.length >= 3);
const roles = JSON.stringify(signals.score);
assert.ok(/15-minute/.test(roles));
assert.ok(/hourly note/i.test(roles));
assert.ok(/does not vote/.test(roles));

function rule(name) {
  const found = signals.rules.find(function (item) { return item.name === name; });
  assert.ok(found, name);
  return found.lines.join(' ');
}
assert.ok(/0\.28/.test(rule('Score needed to enter')) && /0\.35/.test(rule('Score needed to enter')));
assert.strictEqual(signals.rules.find(function (item) { return item.name === 'Score needed to enter'; }).status, 'pending');
assert.ok(/0\.05/.test(rule('Wait for confirmation')) && /10–30/.test(rule('Wait for confirmation')));
assert.strictEqual(signals.rules.find(function (item) { return item.name === 'Wait for confirmation'; }).status, 'live');
assert.ok(/90 minutes/.test(rule('Sit out large opening gaps')) && /1%/.test(rule('Sit out large opening gaps')));
assert.ok(/2:30 pm ET/.test(rule('No new trades late in the day')) && /12:30 pm MT/.test(rule('No new trades late in the day')));
assert.ok(/−0\.20/.test(rule('Do not exit on a small flip')) && /±0\.10/.test(rule('Do not exit on a small flip')));
assert.ok(/2\.0%/.test(rule('Add to confirmed winners')) && /0\.40/.test(rule('Add to confirmed winners')) && /85%/.test(rule('Add to confirmed winners')));
assert.ok(/1\.5%/.test(rule('Loss limit and a pause')) && /30 minutes/.test(rule('Loss limit and a pause')));
assert.ok(/once per position/.test(rule('Sell half on a big gain')));
assert.ok(/3:50 pm ET/.test(rule('Out before the close')));
assert.ok(/0\.35/.test(rule('Before the open')) && /whole share/.test(rule('Before the open')));
assert.ok(signals.risks.some(function (risk) { return /95%/.test(risk.detail); }));
assert.ok(signals.risks.some(function (risk) { return /three losing/i.test(risk.detail); }));

const back = sections.backtesting;
assert.strictEqual(back.archive.sessions_15m, 76);
assert.strictEqual(back.archive.sessions_daily, 769);
assert.deepStrictEqual(back.slippage_bp, [3, 7, 10, 15]);
assert.deepStrictEqual(back.regimes, ['Rising markets', 'Falling markets', 'Sideways markets']);
assert.ok(back.methods.length >= 3);
assert.ok(back.evidence.length >= 4);
back.evidence.forEach(function (item) {
  assert.ok(['pass', 'fail', 'watch', 'gap'].indexOf(item.result) >= 0, item.name);
  assert.ok(item.name && item.detail);
});
assert.ok(back.gaps.length >= 3);
const gapText = back.gaps.map(function (gap) { return gap.name + ' ' + gap.detail; }).join(' ');
assert.ok(/never saw/i.test(gapText) || /step forward/i.test(gapText));
assert.ok(/next morning/i.test(gapText) || /middle of a price bar/i.test(gapText));
assert.ok(/minute-by-minute/i.test(gapText));

const steps = sections.runtime.loops[0].steps.map(function (step) { return step.name; });
assert.deepStrictEqual(steps, [
  'Check stops',
  'Read prices and the account',
  'Gather the market and the news',
  'Score the setup',
  'Run the safety checks',
  'Place the trade and the protective stop'
]);
assert.ok(/7:00 am/.test(sections.runtime.loops[0].window));
assert.strictEqual(sections.runtime.loops[0].primary, true);
assert.ok(sections.runtime.loops.length >= 3);

const seed = [
  ['2026-12-17', 'Can add to a winner', 'watch', ['16.01', '16.33', '2.0', '0.40']],
  ['2026-12-17', 'No new trades after 2:30 pm', 'watch', ['11.22', '16.33', '2:30', '12:30']],
  ['2026-12-17', 'A wider line before exiting', 'watch', ['10.31', '10.68', '0.20', '3.03']],
  ['2026-12-16', 'Sit out a large opening gap', 'live', ['3.88', '9.34', '3.31']],
  ['2026-12-04', 'A lower bar after the open', 'pending', ['0.35', '0.28', '5.41', '8.07']],
  ['2026-12-02', 'A new trade needs a second look', 'live', ['0.05', '3.03', '4.62']],
  ['2026-11-25', 'Sell half a winner only once', 'live', ['3.44', '0.31']]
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

assert.ok(/Last updated: 2026-12-17/.test(spec));
[
  'Core Rule D',
  'Tactical sleeve',
  'Weighted composite',
  '15-minute trend',
  'VWAP',
  'Fast RSI',
  'NFCI',
  'straddle',
  'implied move',
  'basis points',
  'walk-forward',
  'Stop check',
  'Broker snapshot & quote pull',
  'Market, macro & news ingest',
  'Signal engine',
  'Safety check & broker preview',
  'Execution',
  'Logging & broker sell-stop',
  'Up trend',
  'Down trend',
  'Chop'
].forEach(function (bit) {
  assert.ok(spec.indexOf(bit) >= 0, 'spec missing ' + bit);
});
assert.ok(/76/.test(spec) && /769/.test(spec));
assert.ok(/\b3, 7, 10, and 15\b/.test(spec));

assert.strictEqual(/\b(NFCI|VWAP|RSI|Sharpe|ORB|straddle)\b/i.test(raw), false, 'jargon in system.json');
assert.strictEqual(/implied move|basis points?/i.test(raw), false, 'jargon in system.json');
assert.strictEqual(/\$\s?\d/.test(raw), false, 'dollar amount in system.json');
assert.strictEqual(/\$\s?\d/.test(spec), false, 'dollar amount in technical spec');

function assertPublic(blob, label) {
  assert.strictEqual(/\bNicholas\b/i.test(blob), false, 'name ' + label);
  assert.strictEqual(/guard\.py/i.test(blob), false, 'guard ' + label);
  assert.strictEqual(/\/workspace\b/.test(blob), false, 'path ' + label);
  assert.strictEqual(/\/home\//.test(blob), false, 'home ' + label);
  assert.strictEqual(/buying[_ ]?power|account[_ ]?number|\bref_id\b|\binstrument\b/i.test(blob), false, 'broker ' + label);
  assert.strictEqual(/\bdeposits?\b/i.test(blob), false, 'deposit ' + label);
  assert.strictEqual(/cash\W{0,3}\$?\d/i.test(blob), false, 'cash ' + label);
  assert.strictEqual(/\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/i.test(blob), false, 'uuid ' + label);
  assert.strictEqual(/\bstartup\b/i.test(blob), false, 'startup ' + label);
}
[raw, page, script, css, spec].forEach(function (blob, i) { assertPublic(blob, i); });

assert.ok(page.indexOf('app.js') === -1);
assert.ok(page.indexOf('logic.js') === -1);
assert.ok(page.indexOf('/system.js') >= 0);
assert.ok(page.indexOf('/system.css') >= 0);
assert.ok(page.indexOf('/style.css') >= 0);
assert.ok(page.indexOf('href="/"') >= 0);
assert.ok(page.indexOf('aria-current="page"') >= 0);
assert.ok(page.indexOf('https://github.com/nfc-eng/trader-tracker/blob/main/docs/SYSTEM_TECHNICAL.md') >= 0);
assert.ok(index.indexOf('href="/system"') >= 0);
assert.ok(index.indexOf('aria-current="page"') >= 0);
assert.ok(index.indexOf('/app.js') >= 0);
assert.strictEqual(fs.readFileSync('app.js', 'utf8').indexOf('system.json'), -1);
assert.strictEqual(script.indexOf('0.28'), -1);
assert.ok(script.indexOf('/data/system.json') >= 0);
assert.ok(script.indexOf('slippage_bp') === -1 || script.indexOf('/ 100') >= 0);

console.log('system tests ok');
