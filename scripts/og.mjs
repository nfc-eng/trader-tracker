import fs from 'fs';
import path from 'path';
import { createRequire } from 'module';
import sharp from 'sharp';

const require = createRequire(import.meta.url);
const T = require('../logic.js');
const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const equity = JSON.parse(fs.readFileSync(path.join(root, 'data/equity.json'), 'utf8'));
const rep = T.report(equity, new Date(equity.generated_at));
const session = T.sessionLine(rep, { baked: true });
const life = T.lifeLine(rep);
const title = T.pageTitle(rep);
const desc = T.metaDescription(rep);
const alt = 'Teeter account at ' + T.fmtDol(rep.life.current) + '. ' + session.text + '. ' + life.text + '.';

const up = '#0c5c32';
const down = '#8f1d1d';
const ink = '#14201b';
const mute = '#3e5248';
const paper = '#f3f6f2';
function fill(dir) { return dir === 'down' ? down : dir === 'up' ? up : ink; }

const pts = rep.points.length ? rep.points : [{ v: rep.life.current }];
const vals = pts.map(p => Number(p.v));
const base = rep.life.start;
let lo = Math.min(base, ...vals);
let hi = Math.max(base, ...vals);
if (hi - lo < 0.4) { const mid = (hi + lo) / 2; lo = mid - 0.2; hi = mid + 0.2; }
else { const pad = (hi - lo) * 0.12; lo -= pad; hi += pad; }
const x0 = 760, y0 = 150, w = 360, h = 340;
const X = i => pts.length < 2 ? x0 + w / 2 : x0 + (i / (pts.length - 1)) * w;
const Y = v => y0 + (1 - (v - lo) / (hi - lo)) * h;
const d = pts.map((p, i) => (i ? 'L' : 'M') + X(i).toFixed(1) + ',' + Y(Number(p.v)).toFixed(1)).join('');
const yb = Y(base);
const font = path.join(root, 'fonts');

const svg = `<?xml version="1.0" encoding="UTF-8"?>
<svg width="1200" height="630" viewBox="0 0 1200 630" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <style>
      @font-face { font-family: PS; src: url('${font}/PublicSans-Regular.otf'); font-weight: 400; }
      @font-face { font-family: PS; src: url('${font}/PublicSans-SemiBold.otf'); font-weight: 600; }
    </style>
  </defs>
  <rect width="1200" height="630" fill="${paper}"/>
  <path d="M72 78 118 58" stroke="${ink}" stroke-width="6" stroke-linecap="round"/>
  <path d="M95 72 108 98H82Z" fill="${ink}"/>
  <text x="136" y="96" fill="${ink}" font-family="PS, sans-serif" font-size="36" font-weight="600">Teeter</text>
  <text x="72" y="168" fill="${ink}" font-family="PS, sans-serif" font-size="28" font-weight="400">An AI bot trading $100 of real money</text>
  <text x="72" y="300" fill="${ink}" font-family="PS, sans-serif" font-size="92" font-weight="600">${T.fmtDol(rep.life.current)}</text>
  <text x="72" y="380" fill="${fill(session.dir)}" font-family="PS, sans-serif" font-size="32" font-weight="600">${session.text}</text>
  <text x="72" y="432" fill="${fill(life.dir)}" font-family="PS, sans-serif" font-size="32" font-weight="600">${life.text}</text>
  <text x="72" y="560" fill="${mute}" font-family="PS, sans-serif" font-size="22" font-weight="400">Not financial advice. TQQQ and SQQQ are 3x funds.</text>
  <line x1="${x0}" x2="${x0 + w}" y1="${yb.toFixed(1)}" y2="${yb.toFixed(1)}" stroke="${mute}" stroke-width="2" stroke-dasharray="4 6"/>
  ${pts.length < 2
    ? `<circle cx="${x0 + w / 2}" cy="${y0 + h / 2}" r="8" fill="${ink}"/>`
    : `<path d="${d}" fill="none" stroke="${fill(life.dir)}" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>`}
</svg>`;

const forbidden = /account number|buying power|pending deposit|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i;
if (forbidden.test(svg + title + desc + alt)) {
  console.error('OG copy failed the privacy scan');
  process.exit(1);
}

try {
  await sharp(Buffer.from(svg)).png().toFile(path.join(root, 'og.png'));
} catch (err) {
  console.error('Share image failed:', err && err.message ? err.message : err);
  process.exit(1);
}

let html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const put = (re, value) => {
  if (!re.test(html)) throw new Error('missing tag ' + re);
  html = html.replace(re, (_, a, b) => a + value + b);
};
html = html.replace(/<title>[^<]*<\/title>/, () => '<title>' + title + '</title>');
put(/(<meta name="description" content=")[^"]*(")/, desc);
put(/(<meta property="og:title" content=")[^"]*(")/, title);
put(/(<meta property="og:description" content=")[^"]*(")/, desc);
put(/(<meta property="og:image:alt" content=")[^"]*(")/, alt);
put(/(<meta name="twitter:title" content=")[^"]*(")/, title);
put(/(<meta name="twitter:description" content=")[^"]*(")/, desc);
const setText = (id, text) => {
  const re = new RegExp('(<[^>]*id="' + id + '"[^>]*>)([\\s\\S]*?)(</)');
  if (!re.test(html)) throw new Error('missing #' + id);
  html = html.replace(re, (_, open, _inner, close) => open + text + close);
};
setText('sessionLine', session.text);
setText('lifeLine', life.text);
setText('value', T.fmtDol(rep.life.current));
if (rep.asOf) {
  setText('updated', 'Updated ' + T.clockStamp(rep.asOf));
  const dow = T.partsOf(rep.asOf.slice(0, 10)).dowName;
  html = html.replace(/id="updated" data-dow="[^"]*"/, 'id="updated" data-dow="' + dow + '"');
}
fs.writeFileSync(path.join(root, 'index.html'), html);
console.log(title);
console.log(session.text, '|', life.text);
