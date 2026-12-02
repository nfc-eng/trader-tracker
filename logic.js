/* Pure numbers for the public tracker. No broker calls, no private fields. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.Teeter = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const FLAT = 0.005;
  const OPEN_MIN = 7 * 60;
  const CLOSE_MIN = 16 * 60;

  function round2(n) {
    return Math.round((n + Number.EPSILON) * 100) / 100;
  }

  function partsOf(iso) {
    const [y, m, d] = iso.split('-').map(Number);
    const dow = new Date(Date.UTC(y, m - 1, d)).getUTCDay();
    return { y, m, d, dow, dowName: DOW[dow], mon: MON[m - 1] };
  }

  function etNow(date) {
    const fmt = new Intl.DateTimeFormat('en-US', {
      timeZone: 'America/New_York',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
      weekday: 'short'
    });
    const bag = {};
    for (const p of fmt.formatToParts(date)) bag[p.type] = p.value;
    let hour = Number(bag.hour);
    if (hour === 24) hour = 0;
    return {
      iso: `${bag.year}-${bag.month}-${bag.day}`,
      minutes: hour * 60 + Number(bag.minute),
      dowName: bag.weekday,
      dow: DOW.indexOf(bag.weekday)
    };
  }

  function fmtTime(iso) {
    if (!iso || iso.length < 16 || iso === '\u2014') return '';
    const h = Number(iso.slice(11, 13));
    const min = Number(iso.slice(14, 16));
    if (Number.isNaN(h) || Number.isNaN(min)) return '';
    const h12 = (h % 12) || 12;
    const mm = min === 0 ? '' : ':' + String(min).padStart(2, '0');
    return `${h12}${mm} ${h < 12 ? 'am' : 'pm'}`;
  }

  function fmtDol(n, signed) {
    const abs = Math.abs(Number(n)).toFixed(2);
    if (!signed) return (n < 0 ? '\u2212$' : '$') + abs;
    if (n > 0) return '+$' + abs;
    if (n < 0) return '\u2212$' + abs;
    return '$' + abs;
  }

  function fmtPct(n) {
    const abs = Math.abs(Number(n)).toFixed(2);
    if (n > 0) return '+' + abs + '%';
    if (n < 0) return '\u2212' + abs + '%';
    return abs + '%';
  }

  function trimShares(n) {
    return Number(n).toFixed(4).replace(/0+$/, '').replace(/\.$/, '');
  }

  function holdWords(m) {
    m = Math.max(0, Math.round(Number(m) || 0));
    if (m < 60) return m + ' min';
    const h = Math.floor(m / 60);
    const min = m % 60;
    return min ? `${h} hr ${min} min` : `${h} hr`;
  }

  function isFlat(pnl) {
    return Math.abs(Number(pnl)) < FLAT;
  }

  function dayChange(equity, day) {
    const pts = (equity.points || []).filter(p => p.t.slice(0, 10) === day.date);
    const close = pts.length ? Number(pts[pts.length - 1].v) : Number(day.close);
    const open = Number(day.open);
    const pnl = round2(close - open);
    const pct = open ? round2((close / open - 1) * 100) : 0;
    return { pnl, pct, close, open, trades: day.trades || 0, points: pts };
  }

  function lifeChange(equity) {
    const start = Number(equity.starting_capital);
    const pts = equity.points || [];
    const current = pts.length ? Number(pts[pts.length - 1].v) : Number(equity.current_value != null ? equity.current_value : start);
    const pnl = round2(current - start);
    const pct = start ? round2((current / start - 1) * 100) : 0;
    return { start, current, pnl, pct };
  }

  function closedSentence(et) {
    const weekend = et.dow === 0 || et.dow === 6;
    const fridayAfter = et.dow === 5 && et.minutes >= CLOSE_MIN;
    if (weekend || fridayAfter) return 'Market closed. Back Monday at 7:00 am ET.';
    return 'Market closed. Back at 7:00 am ET.';
  }

  function report(equity, now) {
    now = now || new Date();
    const et = etNow(now);
    const daily = equity.daily || [];
    const points = equity.points || [];
    const life = lifeChange(equity);
    const last = daily.length ? daily[daily.length - 1] : null;
    const first = daily.length ? daily[0] : null;
    const ch = last ? dayChange(equity, last) : null;
    const sessionIsToday = !!(last && last.date === et.iso);
    const inHours = et.dow !== 0 && et.dow !== 6 && et.minutes >= OPEN_MIN && et.minutes < CLOSE_MIN;
    const asOf = equity.as_of || equity.generated_at || '';
    let ageMin = Infinity;
    if (asOf) ageMin = (now.getTime() - new Date(asOf).getTime()) / 60000;
    const fresh = sessionIsToday && ageMin <= 20;
    const stale = inHours && !fresh;
    let sessionLabel = 'Today';
    let sessionMode = 'empty';
    if (last && sessionIsToday && et.minutes >= OPEN_MIN) {
      sessionLabel = 'Today';
      sessionMode = 'today';
    } else if (last) {
      sessionLabel = 'Last session (' + partsOf(last.date).dowName + ')';
      sessionMode = 'last';
    }
    return {
      et, life, last, first, ch, points, daily,
      sessionLabel, sessionMode,
      flatSession: !ch || isFlat(ch.pnl),
      flatLife: isFlat(life.pnl),
      inHours, fresh, stale, asOf, ageMin,
      dot: stale ? 'stale' : (inHours && fresh ? 'live' : 'closed'),
      pointCount: points.length,
      closedSentence: closedSentence(et)
    };
  }

  function sessionLine(rep) {
    if (!rep.ch) return { dir: 'flat', text: 'No session yet' };
    if (rep.flatSession) {
      if (rep.sessionMode === 'today') return { dir: 'flat', text: '$0.00 flat today' };
      const rest = rep.sessionLabel.charAt(0).toLowerCase() + rep.sessionLabel.slice(1);
      return { dir: 'flat', text: '$0.00 flat, ' + rest };
    }
    const dir = rep.ch.pnl > 0 ? 'up' : 'down';
    return { dir, text: rep.sessionLabel + ' ' + fmtDol(rep.ch.pnl, true) + ' (' + fmtPct(rep.ch.pct) + ')' };
  }

  function lifeLine(rep) {
    const when = rep.first ? (partsOf(rep.first.date).mon + ' ' + partsOf(rep.first.date).d) : 'the start';
    const started = 'Started with ' + fmtDol(rep.life.start) + ' on ' + when;
    if (rep.pointCount < 2 || (rep.daily.length < 2 && rep.pointCount < 2)) {
      if (rep.flatLife) return { dir: 'flat', text: started, caption: started, dot: true };
    }
    if (rep.pointCount < 2) {
      if (rep.flatLife) return { dir: 'flat', text: started, caption: started, dot: true };
      const dir = rep.life.pnl > 0 ? 'up' : 'down';
      return {
        dir,
        text: 'Since ' + when + ' ' + fmtDol(rep.life.pnl, true) + ' (' + fmtPct(rep.life.pct) + ')',
        caption: started,
        dot: true
      };
    }
    if (rep.flatLife) return { dir: 'flat', text: '$0.00 flat since ' + when, caption: '', dot: false };
    const dir = rep.life.pnl > 0 ? 'up' : 'down';
    return {
      dir,
      text: 'Since ' + when + ' ' + fmtDol(rep.life.pnl, true) + ' (' + fmtPct(rep.life.pct) + ')',
      caption: '',
      dot: false
    };
  }

  function pageTitle(rep) {
    if (rep.flatLife) return 'Teeter: flat on $100';
    const word = rep.life.pnl > 0 ? 'up' : 'down';
    return 'Teeter: ' + word + ' ' + Math.abs(rep.life.pct).toFixed(1) + '% on $100';
  }

  function metaDescription(rep) {
    const life = lifeLine(rep);
    const session = sessionLine(rep);
    const day = rep.last ? (partsOf(rep.last.date).mon + ' ' + partsOf(rep.last.date).d) : 'the latest session';
    return 'Teeter logs a $100 account that trades only TQQQ and SQQQ. Value ' + fmtDol(rep.life.current) + '. ' + life.text + '. ' + session.text + ' (' + day + ').';
  }

  function statusLine(rep, open, trades) {
    const updated = rep.asOf ? ('Updated ' + fmtTime(rep.asOf) + ' ET') : 'No timestamp on the latest price';
    if (rep.stale) {
      const t = rep.asOf ? fmtTime(rep.asOf) : 'the last check';
      return { dot: 'stale', sentence: 'No new prices since ' + t + ' ET.', updated };
    }
    if (rep.dot === 'live') {
      let sentence = 'Trading now. In cash.';
      if (open && open.length) {
        const bits = open.map(o => trimShares(o.shares) + ' ' + o.symbol);
        sentence = 'Trading now. Holding ' + bits.join(' and ') + '.';
      } else if (trades && trades.length) {
        const last = trades[trades.length - 1];
        const tm = fmtTime(last.time);
        sentence = 'Trading now. In cash. Last fill was a ' + last.side + ' of ' + last.symbol + (tm ? ' at ' + tm : '') + '.';
      }
      return { dot: 'live', sentence, updated };
    }
    return { dot: 'closed', sentence: rep.closedSentence, updated };
  }

  function doingCopy(open, trades, rounds) {
    const last = trades && trades.length ? trades[trades.length - 1] : null;
    const quote = last ? (last.why || '') : '';
    const sentences = [];
    if (!last && (!open || !open.length)) {
      return { sentences: ['No orders yet. The account is still the starting stake.'], quote: '' };
    }
    if (open && open.length) {
      const bits = open.map(o => {
        const since = fmtTime(o.since);
        return trimShares(o.shares) + ' shares of ' + o.symbol + ' at an average ' + fmtDol(o.avg_price) + (since ? ' since ' + since + ' ET' : '');
      });
      sentences.push('The bot, MCP, is holding ' + bits.join(', and ') + '.');
    } else {
      sentences.push('The bot, MCP, holds no shares.');
    }
    const rt = (rounds && rounds.length) ? rounds[rounds.length - 1] : null;
    const closedByLast = rt && last && rt.exit_n && rt.exit_n.indexOf(last.n) !== -1 && (!open || !open.length);
    if (closedByLast) {
      const legs = rt.exit_n.length;
      const tm = fmtTime(rt.exit_time);
      sentences.push('At ' + (tm || 'the last check') + ' ET it sold ' + trimShares(rt.shares) + ' ' + rt.symbol + (legs > 1 ? ' in ' + legs + ' fills' : '') + ' and closed the trade.');
      sentences.push('The trade ran ' + holdWords(rt.hold_min) + '. Result ' + fmtDol(rt.pnl, true) + '.');
    } else if (last) {
      const sleeve = (last.sleeve === 'tactical' || last.sleeve === 'core') ? last.sleeve + ' ' : '';
      const tm = fmtTime(last.time);
      const when = tm ? ' at ' + tm + ' ET' : '';
      const pre = last.session === 'pre-market' ? ', before the open' : '';
      sentences.push('The last fill was a ' + sleeve + last.side + ' of ' + trimShares(last.shares) + ' ' + last.symbol + ' at ' + fmtDol(last.price) + when + pre + '.');
    }
    return { sentences: sentences.slice(0, 3), quote };
  }

  function noteList(news) {
    const out = [];
    Object.keys(news || {}).forEach(date => {
      const bot = (news[date] && news[date].bot) || [];
      bot.forEach(n => out.push({
        date,
        time: n.time && n.time !== '\u2014' ? n.time : '',
        text: n.text || '',
        source: n.source || '',
        impact: n.impact || '',
        seen: n.seen || 0
      }));
    });
    out.sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : (b.seen - a.seen)));
    return out;
  }

  function rangePoints(equity, range) {
    const points = equity.points || [];
    const daily = equity.daily || [];
    if (!daily.length) return { points: points.slice(), baseline: Number(equity.starting_capital), kind: 'all' };
    if (range === '1d') {
      const day = daily[daily.length - 1];
      return {
        points: points.filter(p => p.t.slice(0, 10) === day.date),
        baseline: Number(day.open),
        kind: '1d',
        day
      };
    }
    if (range === '1w') {
      const days = daily.slice(-5);
      const set = {};
      days.forEach(d => { set[d.date] = true; });
      return {
        points: points.filter(p => set[p.t.slice(0, 10)]),
        baseline: Number(days[0].open),
        kind: '1w',
        days
      };
    }
    return { points: points.slice(), baseline: Number(equity.starting_capital), kind: 'all' };
  }

  return {
    DOW, MON, FLAT, round2, partsOf, etNow, fmtTime, fmtDol, fmtPct, trimShares, holdWords,
    report, sessionLine, lifeLine, pageTitle, metaDescription, statusLine, doingCopy, noteList, rangePoints
  };
});
